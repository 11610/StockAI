"""
StockAI v5.1 边界情况 TDD 测试。
覆盖失败路径、重试、总审核回退、人工介入。
"""
import sys
sys.path.insert(0, "D:/StockAI")

import asyncio
import pytest
from datetime import datetime

from stockai_v5_kimi.orchestrator.state import (
    PipelineState, StageStatus, StagePhase,
    ValidationStatus, AuditResult
)
from stockai_v5_kimi.agent_runtime.checkpoint import CheckpointManager
from stockai_v5_kimi.validation.engine import ValidationEngine
from stockai_v5_kimi.orchestrator.state_machine import StateMachine
from stockai_v5_kimi.orchestrator.handlers.stage_runner import StageRunner


@pytest.fixture
def fresh_state():
    return PipelineState(
        pipeline_id=f"edge-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        date="2024-06-01",
    )


@pytest.fixture
def checkpoint_mgr(tmp_path):
    return CheckpointManager(checkpoint_dir=str(tmp_path / "checkpoint"))


@pytest.fixture
def validation_engine():
    return ValidationEngine()


# === 边界情况测试 ===

@pytest.mark.asyncio
async def test_t10_validation_fail_then_retry(fresh_state, checkpoint_mgr, validation_engine):
    """
    T-10: S1 产物不符合 Schema 时，必须触发重试。
    """
    sm = StateMachine(
        state=fresh_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
    )

    async def bad_s1(context):
        return {"direction": "bull"}  # 缺少必填字段 position_coeff, macro_score, core_conclusion

    sm.register_handler("S1", bad_s1)
    final = await sm.run()

    retry_logs = [e for e in final.execution_log if e.get("action") == "retry" and e.get("stage") == "S1"]
    assert len(retry_logs) >= 1, "S1 校验失败后应触发重试"

    # 重试耗尽后进入中断
    assert final.status == StageStatus.WAITING_INTERVENTION or final.current_stage == "interrupt"


@pytest.mark.asyncio
async def test_t11_total_audit_fail_backtrack(fresh_state, checkpoint_mgr, validation_engine):
    """
    T-11: 总审核失败后，必须回退到问题 Stage 重新执行。
    """
    runner = StageRunner(agents={})
    sm = StateMachine(
        state=fresh_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
    )
    for s in ['S1', 'S2', 'S3', 'S4', 'S6', 'S7', 'S8']:
        sm.register_handler(s, getattr(runner, f'run_{s.lower()}'))

    # Mock 总审核器：返回 FAIL，定位问题在 S2
    class MockTotalAuditor:
        async def audit(self, products):
            return AuditResult(
                status=ValidationStatus.FAIL,
                stage="S5",
                score=30,
                feedback="板块选择与宏观方向矛盾",
                problem_stage="S2",
                issues=["宏观建议减仓但选了高β板块"]
            )

    sm.total_auditor = MockTotalAuditor()
    final = await sm.run()

    # 验证回退日志
    backtrack_logs = [e for e in final.execution_log if e.get("action") == "total_audit_fail"]
    assert backtrack_logs, "总审核失败后应记录回退日志"

    # 验证 S2 被重新执行（至少执行了 2 次：第一次 + 回退后）
    s1_exec = [e for e in final.execution_log if e.get("stage") == "S1" and e.get("action") == "execute_start"]
    s2_exec = [e for e in final.execution_log if e.get("stage") == "S2" and e.get("action") == "execute_start"]
    assert len(s2_exec) >= 2, f"S2 应被重新执行，实际执行次数: {len(s2_exec)}"

    # 验证总审核反馈被注入到 S2 上下文
    assert final.audit_feedback.get("S2") == "板块选择与宏观方向矛盾" or \
           any(e.get("stage") == "S2" and "total_audit_feedback" in str(e.get("details", {})) for e in final.execution_log)


@pytest.mark.asyncio
async def test_t12_max_retry_exceeded_interrupt(fresh_state, checkpoint_mgr, validation_engine):
    """
    T-12: 同一 Stage 连续失败超过 max_retries(3) 次，必须触发人工介入。
    """
    sm = StateMachine(
        state=fresh_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
        max_retries=2,  # 缩短为 2 次加速测试
    )

    async def always_bad(context):
        return {}  # 空产物，必然 Schema 校验失败

    sm.register_handler("S1", always_bad)
    final = await sm.run()

    assert final.status == StageStatus.WAITING_INTERVENTION
    assert final.current_stage == "interrupt"

    retry_logs = [e for e in final.execution_log if e.get("action") == "retry" and e.get("stage") == "S1"]
    assert len(retry_logs) == 2, f"应重试 2 次，实际 {len(retry_logs)} 次"

    max_retry_logs = [e for e in final.execution_log if e.get("action") == "max_retry_exceeded"]
    assert max_retry_logs, "应记录 max_retry_exceeded 日志"


@pytest.mark.asyncio
async def test_t13_intervention_continue(fresh_state, checkpoint_mgr, validation_engine):
    """
    T-13: 人工介入后选择 continue，流水线应从被中断的 Stage 恢复。
    """
    sm = StateMachine(
        state=fresh_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
        max_retries=1,
    )

    call_count = 0
    async def flaky_s1(context):
        nonlocal call_count
        call_count += 1
        if call_count <= 2:
            return {}  # 前两次失败
        return {
            "direction": "bull",
            "position_coeff": 0.8,
            "macro_score": 70,
            "core_conclusion": "经济复苏"
        }

    sm.register_handler("S1", flaky_s1)

    # 在后台运行状态机
    task = asyncio.create_task(sm.run())

    # 等待状态机进入中断
    for _ in range(50):
        if sm.state.current_stage == "interrupt":
            break
        await asyncio.sleep(0.01)
    assert sm.state.current_stage == "interrupt", "状态机未进入中断状态"

    # 提交 continue 决策
    sm.submit_intervention("continue")
    final = await task

    assert final.status == StageStatus.COMPLETED
    assert "S1" in final.products
    assert final.products["S1"]["direction"] == "bull"


@pytest.mark.asyncio
async def test_t14_checkpoint_resume(fresh_state, checkpoint_mgr, validation_engine):
    """
    T-14: 从 checkpoint 恢复后，应继续执行而非从头开始。
    """
    runner = StageRunner(agents={})
    sm = StateMachine(
        state=fresh_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
    )
    for s in ['S1', 'S2', 'S3', 'S4', 'S6', 'S7', 'S8']:
        sm.register_handler(s, getattr(runner, f'run_{s.lower()}'))

    # 先跑完一次
    final = await sm.run()
    assert final.status == StageStatus.COMPLETED

    # 从 checkpoint 加载
    loaded = checkpoint_mgr.load(final.pipeline_id)
    assert loaded is not None
    assert loaded.current_stage == "done"
    assert loaded.status == StageStatus.COMPLETED
    assert len(loaded.products) == 7


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
