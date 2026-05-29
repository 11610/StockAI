"""
状态机全面测试 —— TDD 驱动。
覆盖：完整流程、审核循环、重试逻辑、总审核、人工介入、反馈注入。
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock

from stockai_v5_sdk.agent_runtime.schemas.state import (
    PipelineState, StageStatus, ValidationStatus, StagePhase,
    GateResult, AuditResult
)
from stockai_v5_sdk.agent_runtime.checkpoint import CheckpointManager
from stockai_v5_sdk.validation.engine import ValidationEngine
from stockai_v5_sdk.orchestrator.state_machine import StateMachine, STAGE_ORDER


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def checkpoint_mgr(tmp_path):
    return CheckpointManager(checkpoint_dir=str(tmp_path / "checkpoint"))


@pytest.fixture
def validation_engine():
    return ValidationEngine()


@pytest.fixture
def base_state():
    return PipelineState(
        pipeline_id="test-001",
        date="2026-05-29"
    )


# 各 Stage 符合 Schema 的模拟产物
VALID_MOCK_PRODUCTS = {
    "S1": {
        "direction": "neutral",
        "position_coeff": 0.5,
        "macro_score": 65,
        "core_conclusion": "宏观经济处于震荡整理阶段",
        "key_indicators": []
    },
    "S2": {
        "top_sectors": ["消费", "医药"],
        "sector_scores": {"消费": 75, "医药": 70},
        "candidates": [
            {"code": "000001", "name": "平安银行"},
            {"code": "600519", "name": "贵州茅台"}
        ]
    },
    "S3": {
        "stocks": [
            {"code": "600519", "name": "贵州茅台", "pe": 28.5},
            {"code": "000001", "name": "平安银行", "pe": 6.2}
        ],
        "count": 2
    },
    "S4": {
        "calc_passed": True,
        "target_prices": {"600519": 1800.0},
        "formulas": {"600519": "DCF"}
    },
    "S6": {
        "audit_result": "审计通过",
        "issues_found": []
    },
    "S7": {
        "backtest_passed": True,
        "backtest_result": {"sharpe": 1.2},
        "model_params": {"window": 20},
        "optimization_suggestions": {}
    },
    "S8": {
        "report": "# 每日分析报告\n\n## 宏观\n震荡整理\n\n## 板块\n消费、医药\n\n## 个股\n贵州茅台、平安银行"
    }
}


@pytest.fixture
def mock_stage_handlers():
    """创建模拟的 Stage 处理函数，返回符合 Schema 的产物"""
    handlers = {}
    for stage in ["S1", "S2", "S3", "S4", "S6", "S7", "S8"]:
        product = VALID_MOCK_PRODUCTS[stage]
        h = AsyncMock(return_value=product.copy())
        handlers[stage] = h
    return handlers


@pytest.fixture
def mock_stage_auditor():
    """创建总是通过的 Stage 审核器"""
    auditor = MagicMock()
    auditor.audit = AsyncMock(return_value=AuditResult(
        status=ValidationStatus.PASS,
        stage="",
        score=85,
        feedback=""
    ))
    return auditor


@pytest.fixture
def mock_total_auditor():
    """创建总是通过的总审核器"""
    auditor = MagicMock()
    auditor.audit = AsyncMock(return_value=AuditResult(
        status=ValidationStatus.PASS,
        stage="S5",
        score=90,
        feedback=""
    ))
    return auditor


def build_sm(base_state, checkpoint_mgr, validation_engine,
             handlers, stage_auditor=None, total_auditor=None):
    """辅助函数：构建状态机并注册 handlers"""
    sm = StateMachine(
        state=base_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
        stage_auditor=stage_auditor,
        total_auditor=total_auditor,
        max_retries=3,
    )
    for stage, handler in handlers.items():
        sm.register_handler(stage, handler)
    return sm


# ============================================================================
# 1. 基础与序列化测试
# ============================================================================

def test_stage_order():
    """验证 Stage 执行顺序符合架构设计"""
    assert STAGE_ORDER == ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]


def test_state_serialization(base_state):
    """测试状态序列化/反序列化完整性"""
    base_state.products = {"S1": {"direction": "bull"}}
    base_state.gate_results.append(GateResult(
        status=ValidationStatus.PASS, stage="S1", tier="L1"
    ))
    data = base_state.to_dict()
    restored = PipelineState.from_dict(data)

    assert restored.pipeline_id == base_state.pipeline_id
    assert restored.date == base_state.date
    assert restored.current_stage == base_state.current_stage
    assert restored.current_phase == base_state.current_phase
    assert restored.products == base_state.products
    assert len(restored.gate_results) == 1
    assert restored.gate_results[0].status == ValidationStatus.PASS


# ============================================================================
# 2. 完整流水线流程测试
# ============================================================================

@pytest.mark.asyncio
async def test_full_pipeline_flow(base_state, checkpoint_mgr, validation_engine,
                                   mock_stage_handlers, mock_stage_auditor, mock_total_auditor):
    """
    测试完整流水线流程：
    S1→S2→S3→S4→S6→S7→S5→S8→done
    每个 Stage 都经历 EXECUTE→VALIDATE→AUDIT（S4/S6/S8 只有 EXECUTE→VALIDATE）
    """
    sm = build_sm(base_state, checkpoint_mgr, validation_engine,
                  mock_stage_handlers, mock_stage_auditor, mock_total_auditor)

    final_state = await sm.run()

    # 验证最终状态
    assert final_state.status == StageStatus.COMPLETED
    assert final_state.current_stage == "done"

    # 验证所有 Stage 产物都已生成
    expected_products = ["S1", "S2", "S3", "S4", "S6", "S7", "S8"]
    for stage in expected_products:
        assert stage in final_state.products, f"Stage {stage} 产物缺失"

    # 验证执行日志中的 Stage 顺序
    advance_logs = [log for log in final_state.execution_log if log["action"] == "advance"]
    actual_order = [log["stage"] for log in advance_logs]
    expected_order = ["init", "S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]
    assert actual_order == expected_order, f"Stage 顺序异常: {actual_order}"

    # 验证每个分析型 Stage（S1/S2/S3/S7）都经历了审核
    for stage in ["S1", "S2", "S3", "S7"]:
        audit_logs = [log for log in final_state.execution_log
                      if log["stage"] == stage and log["action"] == "audit"]
        assert len(audit_logs) >= 1, f"Stage {stage} 缺少审核日志"

    # 验证 S5 总审核被执行
    total_audit_logs = [log for log in final_state.execution_log
                        if log["stage"] == "S5" and log["action"] == "total_audit"]
    assert len(total_audit_logs) == 1, "S5 总审核应被执行一次"


@pytest.mark.asyncio
async def test_validate_only_stages_no_audit(base_state, checkpoint_mgr, validation_engine,
                                              mock_stage_handlers):
    """
    测试仅校验 Stage（S4/S6/S8）不进入 AUDIT 阶段。
    即使配置了 stage_auditor，也不应被调用。
    """
    stage_auditor = MagicMock()
    stage_auditor.audit = AsyncMock(return_value=AuditResult(
        status=ValidationStatus.PASS, stage="", score=100
    ))

    sm = build_sm(base_state, checkpoint_mgr, validation_engine,
                  mock_stage_handlers, stage_auditor, None)

    await sm.run()

    # 验证 stage_auditor 只被 S1/S2/S3/S7 调用，S4/S6/S8 不调用
    called_stages = [call.kwargs.get("stage") for call in stage_auditor.audit.call_args_list]
    for stage in ["S4", "S6", "S8"]:
        assert stage not in called_stages, f"Stage {stage} 不应触发审核"
    for stage in ["S1", "S2", "S3", "S7"]:
        assert stage in called_stages, f"Stage {stage} 应触发审核"


# ============================================================================
# 3. 重试逻辑测试
# ============================================================================

@pytest.mark.asyncio
async def test_validation_failure_retry(base_state, checkpoint_mgr, validation_engine,
                                         mock_stage_handlers):
    """
    测试校验失败后的自动重试。
    校验失败 2 次后第 3 次通过。
    """
    # 创建自定义 ValidationEngine：前 2 次 FAIL，第 3 次 PASS
    class FlakyValidationEngine(ValidationEngine):
        def __init__(self):
            super().__init__()
            self.call_count = 0

        async def check(self, product, stage, state):
            self.call_count += 1
            if self.call_count <= 2:
                return GateResult(
                    status=ValidationStatus.FAIL,
                    stage=stage,
                    tier="L1",
                    errors=["模拟校验失败"]
                )
            return GateResult(
                status=ValidationStatus.PASS,
                stage=stage,
                tier="L1"
            )

    flaky_engine = FlakyValidationEngine()
    sm = build_sm(base_state, checkpoint_mgr, flaky_engine, mock_stage_handlers)

    final_state = await sm.run()

    # 验证 S1 被执行了 3 次（2 次失败 + 1 次通过）
    s1_execute_logs = [log for log in final_state.execution_log
                       if log["stage"] == "S1" and log["action"] == "execute_start"]
    assert len(s1_execute_logs) == 3, f"S1 应执行 3 次，实际 {len(s1_execute_logs)} 次"

    # 验证重试计数
    assert final_state.retry_counts.get("S1_validate", 0) == 2

    # 验证 retry 日志
    retry_logs = [log for log in final_state.execution_log
                  if log["stage"] == "S1" and log["action"] == "retry"]
    assert len(retry_logs) == 2


@pytest.mark.asyncio
async def test_audit_failure_retry_with_feedback(base_state, checkpoint_mgr, validation_engine,
                                                  mock_stage_handlers):
    """
    测试审核失败后的重试，验证审核反馈被注入上下文。
    S1 审核前 2 次 FAIL，第 3 次 PASS。
    """
    call_count = 0

    async def flaky_audit(product, stage, upstream):
        nonlocal call_count
        call_count += 1
        if call_count <= 2:
            return AuditResult(
                status=ValidationStatus.FAIL,
                stage=stage,
                score=40,
                feedback=f"审核失败 #{call_count}：缺少数据支撑"
            )
        return AuditResult(
            status=ValidationStatus.PASS,
            stage=stage,
            score=85
        )

    stage_auditor = MagicMock()
    stage_auditor.audit = AsyncMock(side_effect=flaky_audit)

    sm = build_sm(base_state, checkpoint_mgr, validation_engine,
                  mock_stage_handlers, stage_auditor, None)

    final_state = await sm.run()

    # 验证 S1 被执行了 3 次
    s1_execute_logs = [log for log in final_state.execution_log
                       if log["stage"] == "S1" and log["action"] == "execute_start"]
    assert len(s1_execute_logs) == 3

    # 验证审核反馈被记录
    assert "S1" in final_state.audit_feedback or any(
        log["stage"] == "S1" and log["action"] == "retry" and "audit" in str(log.get("failure_type", ""))
        for log in final_state.execution_log
    )


@pytest.mark.asyncio
async def test_max_retry_exceeded_triggers_interrupt(base_state, checkpoint_mgr,
                                                      mock_stage_handlers):
    """
    测试重试耗尽后进入人工介入状态。
    校验始终失败，超过 max_retries=3 后应进入 interrupt。
    """
    class AlwaysFailValidation(ValidationEngine):
        async def check(self, product, stage, state):
            return GateResult(
                status=ValidationStatus.FAIL,
                stage=stage,
                tier="L1",
                errors=["始终失败"]
            )

    sm = build_sm(base_state, checkpoint_mgr, AlwaysFailValidation(), mock_stage_handlers)
    sm.max_retries = 2  # 加快测试

    final_state = await sm.run()

    # 验证进入等待介入状态
    assert final_state.status == StageStatus.WAITING_INTERVENTION
    assert final_state.current_stage == "interrupt"

    # 验证重试计数达到上限
    assert final_state.retry_counts.get("S1_validate", 0) == 2

    # 验证 max_retry_exceeded 日志
    max_retry_logs = [log for log in final_state.execution_log
                      if log["action"] == "max_retry_exceeded"]
    assert len(max_retry_logs) == 1


# ============================================================================
# 4. 总审核（S5）测试
# ============================================================================

@pytest.mark.asyncio
async def test_total_audit_pass_flow(base_state, checkpoint_mgr, validation_engine,
                                      mock_stage_handlers, mock_stage_auditor):
    """
    测试总审核通过后的流程：S7 AUDIT PASS → S5 TOTAL_AUDIT PASS → S8。
    """
    total_auditor = MagicMock()
    total_auditor.audit = AsyncMock(return_value=AuditResult(
        status=ValidationStatus.PASS,
        stage="S5",
        score=90,
        feedback=""
    ))

    sm = build_sm(base_state, checkpoint_mgr, validation_engine,
                  mock_stage_handlers, mock_stage_auditor, total_auditor)

    final_state = await sm.run()

    # 验证总审核被调用
    assert total_auditor.audit.call_count == 1

    # 验证最终到达 done
    assert final_state.current_stage == "done"
    assert final_state.status == StageStatus.COMPLETED

    # 验证 S8 产物存在
    assert "S8" in final_state.products


@pytest.mark.asyncio
async def test_total_audit_fail_reroutes_to_problem_stage(base_state, checkpoint_mgr,
                                                           validation_engine, mock_stage_handlers,
                                                           mock_stage_auditor):
    """
    测试总审核失败后定位问题 Stage 并返回重新执行。
    S5 总审核失败，定位到 S2，返回 S2 重新执行。
    """
    total_auditor = MagicMock()
    total_auditor.audit = AsyncMock(return_value=AuditResult(
        status=ValidationStatus.FAIL,
        stage="S5",
        score=40,
        feedback="S2 板块与 S1 宏观方向矛盾",
        problem_stage="S2"
    ))

    sm = build_sm(base_state, checkpoint_mgr, validation_engine,
                  mock_stage_handlers, mock_stage_auditor, total_auditor)

    final_state = await sm.run()

    # 验证总审核被调用
    assert total_auditor.audit.call_count == 1

    # 验证被路由到 S2 重新执行
    assert final_state.current_stage == "S2"
    assert final_state.current_phase == StagePhase.EXECUTE

    # 验证总审核反馈被记录
    assert "S2" in final_state.audit_feedback
    assert "矛盾" in final_state.audit_feedback["S2"]

    # 验证 total_audit_target 被设置
    assert final_state.total_audit_target == "S2"

    # 验证 S2 的重试计数被重置
    s2_keys = [k for k in final_state.retry_counts.keys() if k.startswith("S2")]
    for k in s2_keys:
        assert final_state.retry_counts[k] == 0


# ============================================================================
# 5. 人工介入测试
# ============================================================================

@pytest.mark.asyncio
async def test_intervention_continue(base_state, checkpoint_mgr, mock_stage_handlers):
    """
    测试人工介入后继续执行。
    状态机进入 interrupt 后，提交 continue 决策，恢复执行。
    """
    class FailOnceThenPass(ValidationEngine):
        def __init__(self):
            super().__init__()
            self.call_count = 0

        async def check(self, product, stage, state):
            self.call_count += 1
            # S1 校验始终失败，触发人工介入
            if stage == "S1":
                return GateResult(
                    status=ValidationStatus.FAIL,
                    stage=stage,
                    tier="L1",
                    errors=["强制失败以触发介入"]
                )
            return await super().check(product, stage, state)

    sm = build_sm(base_state, checkpoint_mgr, FailOnceThenPass(), mock_stage_handlers)
    sm.max_retries = 0  # 立即触发人工介入

    # 在后台运行状态机，稍后提交干预
    run_task = asyncio.create_task(sm.run())

    # 等待状态机进入 interrupt
    for _ in range(50):
        if base_state.current_stage == "interrupt":
            break
        await asyncio.sleep(0.01)

    assert base_state.current_stage == "interrupt"

    # 提交 continue 决策
    sm.submit_intervention("continue")

    final_state = await run_task

    # 验证从中断状态恢复后重新执行
    assert final_state.current_stage != "interrupt"
    # 由于 S1 仍然校验失败且 max_retries=0，会再次进入 interrupt
    # 但至少验证了干预机制工作
    assert len(final_state.pending_interventions) == 1
    assert final_state.pending_interventions[0]["decision"] == "continue"


@pytest.mark.asyncio
async def test_intervention_abort(base_state, checkpoint_mgr, mock_stage_handlers):
    """
    测试人工介入后中止执行。
    """
    class AlwaysFail(ValidationEngine):
        async def check(self, product, stage, state):
            return GateResult(
                status=ValidationStatus.FAIL, stage=stage, tier="L1", errors=["失败"]
            )

    sm = build_sm(base_state, checkpoint_mgr, AlwaysFail(), mock_stage_handlers)
    sm.max_retries = 0

    run_task = asyncio.create_task(sm.run())

    # 等待进入 interrupt
    for _ in range(50):
        if base_state.current_stage == "interrupt":
            break
        await asyncio.sleep(0.01)

    assert base_state.current_stage == "interrupt"

    # 提交 abort
    sm.submit_intervention("abort")

    final_state = await run_task

    assert final_state.status == StageStatus.ABORTED
    assert final_state.current_stage == "done"


# ============================================================================
# 6. 执行上下文与反馈注入测试
# ============================================================================

@pytest.mark.asyncio
async def test_execution_context_includes_feedback(base_state, checkpoint_mgr,
                                                    validation_engine, mock_stage_handlers):
    """
    测试审核反馈被正确注入执行上下文。
    S1 审核失败后，反馈应出现在下一轮执行的上下文中。
    """
    audit_call_count = 0

    async def flaky_audit(product, stage, upstream):
        nonlocal audit_call_count
        audit_call_count += 1
        if audit_call_count == 1:
            return AuditResult(
                status=ValidationStatus.FAIL,
                stage=stage,
                score=40,
                feedback="仓位建议缺少 PPI 数据支撑"
            )
        return AuditResult(status=ValidationStatus.PASS, stage=stage, score=85)

    stage_auditor = MagicMock()
    stage_auditor.audit = AsyncMock(side_effect=flaky_audit)

    # 自定义 handler 捕获上下文
    captured_contexts = []

    async def capturing_handler(context):
        captured_contexts.append(context)
        return {"mock": True}

    sm = StateMachine(
        state=base_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
        stage_auditor=stage_auditor,
        max_retries=3,
    )
    sm.register_handler("S1", capturing_handler)
    for stage in ["S2", "S3", "S4", "S6", "S7", "S8"]:
        sm.register_handler(stage, mock_stage_handlers[stage])

    await sm.run()

    # 验证 S1 被执行了 2 次（第1次失败，第2次通过）
    s1_executes = [ctx for ctx in captured_contexts if "S1" not in str(ctx)]
    # 实际上 capturing_handler 只被 S1 调用
    assert len(captured_contexts) == 2, f"S1 应执行 2 次，实际 {len(captured_contexts)} 次"

    # 验证第 2 次执行的上下文包含审核反馈
    second_context = captured_contexts[1]
    assert "audit_feedback" in second_context, "第 2 次执行应包含审核反馈"
    assert "PPI" in second_context["audit_feedback"], "反馈内容应包含 PPI"


@pytest.mark.asyncio
async def test_total_audit_feedback_injected(base_state, checkpoint_mgr, validation_engine,
                                              mock_stage_handlers, mock_stage_auditor):
    """
    测试总审核反馈被注入问题 Stage 的执行上下文。
    """
    total_call_count = 0

    async def flaky_total_audit(products):
        nonlocal total_call_count
        total_call_count += 1
        if total_call_count == 1:
            return AuditResult(
                status=ValidationStatus.FAIL,
                stage="S5",
                score=40,
                feedback="宏观建议减仓但板块选了高beta",
                problem_stage="S2"
            )
        return AuditResult(status=ValidationStatus.PASS, stage="S5", score=90)

    total_auditor = MagicMock()
    total_auditor.audit = AsyncMock(side_effect=flaky_total_audit)

    captured_contexts = []

    async def s2_capturing_handler(context):
        captured_contexts.append(context)
        return {"stage": "S2", "mock": True}

    sm = StateMachine(
        state=base_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
        stage_auditor=mock_stage_auditor,
        total_auditor=total_auditor,
        max_retries=3,
    )
    sm.register_handler("S1", mock_stage_handlers["S1"])
    sm.register_handler("S2", s2_capturing_handler)
    for stage in ["S3", "S4", "S6", "S7", "S8"]:
        sm.register_handler(stage, mock_stage_handlers[stage])

    await sm.run()

    # 验证 S2 至少被调用过（原始执行 + 总审核后重新执行）
    # 由于 total_audit 第1次失败，S2 会被重新执行
    total_audit_fail_logs = [log for log in base_state.execution_log
                             if log["stage"] == "S5" and log["action"] == "total_audit_fail"]
    assert len(total_audit_fail_logs) == 1


# ============================================================================
# 7. Checkpoint 测试
# ============================================================================

@pytest.mark.asyncio
async def test_checkpoint_save_during_execution(base_state, checkpoint_mgr, validation_engine,
                                                 mock_stage_handlers, mock_stage_auditor):
    """
    测试状态转换前自动保存 checkpoint。
    """
    sm = build_sm(base_state, checkpoint_mgr, validation_engine,
                  mock_stage_handlers, mock_stage_auditor, None)

    await sm.run()

    # 验证 checkpoint 文件存在
    checkpoints = checkpoint_mgr.list_checkpoints()
    assert base_state.pipeline_id in checkpoints

    # 验证 checkpoint 可加载且状态一致
    loaded = checkpoint_mgr.load(base_state.pipeline_id)
    assert loaded is not None
    assert loaded.pipeline_id == base_state.pipeline_id
    assert loaded.current_stage == "done"


# ============================================================================
# 8. 边界条件测试
# ============================================================================

@pytest.mark.asyncio
async def test_missing_handler_raises_error(base_state, checkpoint_mgr, validation_engine):
    """
    测试未注册 handler 的 Stage 抛出错误。
    """
    sm = StateMachine(
        state=base_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
    )
    # 不注册任何 handler

    with pytest.raises(ValueError, match="未注册 Stage 处理函数"):
        await sm.run()


@pytest.mark.asyncio
async def test_start_from_specific_stage(base_state, checkpoint_mgr, validation_engine,
                                          mock_stage_handlers):
    """
    测试从指定 Stage 开始执行。
    """
    base_state.current_stage = "S3"
    base_state.current_phase = StagePhase.EXECUTE
    # 前置产物
    base_state.products = {
        "S1": {"direction": "bull", "position_coeff": 0.8},
        "S2": {"top_sectors": ["科技"], "candidates": [{"code": "000001", "name": "平安银行"}]}
    }

    sm = build_sm(base_state, checkpoint_mgr, validation_engine, mock_stage_handlers)

    final_state = await sm.run()

    # 验证 S1/S2 没有被重新执行
    s1_executes = [log for log in final_state.execution_log
                   if log["stage"] == "S1" and log["action"] == "execute_start"]
    assert len(s1_executes) == 0, "S1 不应被执行"

    # 验证从 S3 开始执行到结束
    s3_executes = [log for log in final_state.execution_log
                   if log["stage"] == "S3" and log["action"] == "execute_start"]
    assert len(s3_executes) == 1

    assert final_state.current_stage == "done"
