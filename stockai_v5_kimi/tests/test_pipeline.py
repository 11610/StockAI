"""
StockAI v5.1 Pipeline TDD 测试。
基于架构文档 11.1 状态流转图定义的行为。
"""
import sys
sys.path.insert(0, "D:/StockAI")

import asyncio
import pytest
from datetime import datetime

from stockai_v5_kimi.orchestrator.state import (
    PipelineState, StageStatus, StagePhase,
    ValidationStatus, GateResult, AuditResult
)
from stockai_v5_kimi.agent_runtime.checkpoint import CheckpointManager
from stockai_v5_kimi.validation.engine import ValidationEngine
from stockai_v5_kimi.orchestrator.state_machine import (
    StateMachine, STAGES_WITH_AUDIT, STAGES_VALIDATE_ONLY, STAGE_ORDER
)
from stockai_v5_kimi.orchestrator.handlers.stage_runner import StageRunner


# === Fixtures ===

@pytest.fixture
def fresh_state():
    """创建全新流水线状态"""
    return PipelineState(
        pipeline_id=f"test-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        date="2024-06-01",
    )


@pytest.fixture
def checkpoint_mgr(tmp_path):
    """创建临时 checkpoint 管理器"""
    return CheckpointManager(checkpoint_dir=str(tmp_path / "checkpoint"))


@pytest.fixture
def validation_engine():
    return ValidationEngine()


@pytest.fixture
def stage_runner():
    return StageRunner(agents={})


@pytest.fixture
def mock_state_machine(fresh_state, checkpoint_mgr, validation_engine, stage_runner):
    """创建绑定 Mock Handler 的状态机"""
    sm = StateMachine(
        state=fresh_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
    )
    for s in ['S1', 'S2', 'S3', 'S4', 'S6', 'S7', 'S8']:
        sm.register_handler(s, getattr(stage_runner, f'run_{s.lower()}'))
    return sm


# === TDD 测试集 ===

@pytest.mark.asyncio
async def test_t01_all_stages_produced(mock_state_machine):
    """
    T-01: 完整流水线后，所有 Stage 产物必须存在。
    依据：架构文档 11.1 流程图 S1→S2→S3→S4→S6→S7→S5→S8
    """
    sm = mock_state_machine
    final = await sm.run()

    expected_stages = ['S1', 'S2', 'S3', 'S4', 'S6', 'S7', 'S8']
    missing = [s for s in expected_stages if s not in final.products]
    assert not missing, f"缺失 Stage 产物: {missing}"

    # S5 总审核产物：当前设计 S5 不生成产物（只审核），但记录 gate_results
    # 如果未来 S5 生成产物，可取消注释
    # assert "S5" in final.products or any(r.stage == "S5" for r in final.gate_results)


@pytest.mark.asyncio
async def test_t02_stage_execution_order(mock_state_machine):
    """
    T-02: 执行日志中的 Stage 顺序必须符合 STAGE_ORDER。
    依据：架构文档 6.1 主数据流 + 11.1 状态流转图
    """
    sm = mock_state_machine
    final = await sm.run()

    # 提取 execute_start 的 stage 序列（S5 总审核无 EXECUTE 阶段）
    exec_stages = [
        e["stage"] for e in final.execution_log
        if e.get("action") == "execute_start"
    ]
    expected = ["S1", "S2", "S3", "S4", "S6", "S7", "S8"]
    assert exec_stages == expected, (
        f"Stage 执行顺序错误: 实际={exec_stages}, 期望={expected}"
    )

    # 验证 S5 总审核确实执行了（以 total_audit action 记录）
    total_audit_logs = [
        e for e in final.execution_log
        if e.get("stage") == "S5" and e.get("action") == "total_audit"
    ]
    assert total_audit_logs, "S5 总审核未执行"


@pytest.mark.asyncio
async def test_t03_s3_audit_goes_to_s4_not_s5(mock_state_machine):
    """
    T-03: S3 审核通过后必须进入 S4，不能直接跳 S5。
    Bug: 当前代码 S3 AUDIT PASS 后直接设 current_stage='S5'，跳过 S4/S6/S7。
    """
    sm = mock_state_machine
    await sm.run()

    # 验证 S4, S6, S7 都被执行过
    assert "S4" in sm.state.products, "S4 未被执行（S3 后直接跳 S5 的 bug）"
    assert "S6" in sm.state.products, "S6 未被执行"
    assert "S7" in sm.state.products, "S7 未被执行"


@pytest.mark.asyncio
async def test_t04_checkpoint_roundtrip(fresh_state, checkpoint_mgr):
    """
    T-04: PipelineState 必须可序列化/反序列化，且字段一致。
    """
    state = fresh_state
    state.products = {"S1": {"direction": "bull"}}
    state.gate_results.append(
        GateResult(status=ValidationStatus.PASS, stage="S1", tier="L1")
    )

    path = checkpoint_mgr.save(state)
    loaded = checkpoint_mgr.load(state.pipeline_id)

    assert loaded is not None, "加载 checkpoint 失败"
    assert loaded.pipeline_id == state.pipeline_id
    assert loaded.date == state.date
    assert loaded.products == state.products
    assert len(loaded.gate_results) == 1
    assert loaded.gate_results[0].stage == "S1"
    assert loaded.gate_results[0].status == ValidationStatus.PASS


@pytest.mark.asyncio
async def test_t05_audit_feedback_injected_on_retry(mock_state_machine):
    """
    T-05: 审核失败后重试，反馈必须注入执行上下文。
    依据：架构文档 11.2 _build_execution_context
    """
    sm = mock_state_machine
    sm.state.audit_feedback["S1"] = "仓位建议缺少 PPI 数据支撑"

    ctx = sm._build_execution_context("S1")
    assert "audit_feedback" in ctx, "审核反馈未注入上下文"
    assert ctx["audit_feedback"] == "仓位建议缺少 PPI 数据支撑"

    # 注入后应从 state 中移除
    assert "S1" not in sm.state.audit_feedback


@pytest.mark.asyncio
async def test_t06_total_audit_feedback_injected(mock_state_machine):
    """
    T-06: 总审核失败后返回问题 Stage，总审核反馈必须注入上下文。
    Bug: 当前 _build_execution_context 先 del 了普通 feedback，导致 total_audit_feedback 永远检查不到。
    """
    sm = mock_state_machine
    sm.state.total_audit_target = "S1"
    sm.state.audit_feedback["S1"] = "总审核反馈：宏观方向与板块选择矛盾"

    ctx = sm._build_execution_context("S1")
    assert "total_audit_feedback" in ctx, "总审核反馈未注入上下文"
    assert ctx["total_audit_feedback"] == "总审核反馈：宏观方向与板块选择矛盾"
    assert sm.state.total_audit_target is None


@pytest.mark.asyncio
async def test_t07_stages_with_audit_have_audit_phase(mock_state_machine):
    """
    T-07: S1/S2/S3/S7 必须有审核阶段（AUDIT）。
    S4/S6/S8 只有校验阶段（VALIDATE）。
    """
    sm = mock_state_machine
    await sm.run()

    for stage in STAGES_WITH_AUDIT:
        audit_logs = [e for e in sm.state.execution_log
                      if e.get("stage") == stage and e.get("action") == "audit"]
        assert audit_logs, f"{stage} 缺少审核日志（应有 AUDIT 阶段）"

    for stage in STAGES_VALIDATE_ONLY:
        audit_logs = [e for e in sm.state.execution_log
                      if e.get("stage") == stage and e.get("action") == "audit"]
        assert not audit_logs, f"{stage} 不应有审核日志（VALIDATE_ONLY）"


@pytest.mark.asyncio
async def test_t08_s5_total_audit_runs_after_s7(mock_state_machine):
    """
    T-08: S5 总审核必须在 S7 之后执行。
    """
    sm = mock_state_machine
    await sm.run()

    # S5 无 execute_start，用 total_audit action 判断
    s7_logs = [i for i, e in enumerate(sm.state.execution_log)
               if e.get("stage") == "S7" and e.get("action") == "execute_start"]
    s5_logs = [i for i, e in enumerate(sm.state.execution_log)
               if e.get("stage") == "S5" and e.get("action") == "total_audit"]
    assert s7_logs, "S7 未执行"
    assert s5_logs, "S5 总审核未执行"
    assert s5_logs[0] > s7_logs[0], "S5 总审核必须在 S7 之后执行"


@pytest.mark.asyncio
async def test_t09_pipeline_state_fields_complete():
    """
    T-09: PipelineState 必须包含文档定义的所有关键字段。
    依据：架构文档 10.1 PipelineState 定义
    """
    state = PipelineState(pipeline_id="t09", date="2024-06-01")

    required_fields = [
        "pipeline_id", "date", "current_stage", "current_phase",
        "products", "gate_results", "retry_counts", "audit_feedback",
        "total_audit_target", "execution_log", "status",
    ]
    for f in required_fields:
        assert hasattr(state, f), f"PipelineState 缺少字段: {f}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
