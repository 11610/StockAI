"""
测试 LangGraph 条件边路由逻辑
严格验证架构方案 v5.1 的 Stage 流转规则
"""

import pytest
from orchestrator.state import create_initial_state, StagePhase, StageStatus, ValidationStatus, GateResult
from orchestrator.nodes.stage_nodes import (
    _advance_to_next_stage,
    should_intervene,
    route_after_validate,
    route_after_audit,
    route_after_total_audit,
    is_done,
)
from orchestrator.graph import (
    _route_after_validate,
    _route_after_audit,
    _route_after_total_audit,
    _route_after_retry,
)


class TestAdvanceToNextStage:
    """测试 Stage 推进逻辑"""

    def test_s1_to_s2(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        result = _advance_to_next_stage(state)
        assert result["current_stage"] == "S2"
        assert result["current_phase"] == StagePhase.EXECUTE.value

    def test_s3_to_s4(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S3"
        result = _advance_to_next_stage(state)
        assert result["current_stage"] == "S4"

    def test_s7_to_s5(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S7"
        result = _advance_to_next_stage(state)
        assert result["current_stage"] == "S5"

    def test_s5_to_s8(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S5"
        result = _advance_to_next_stage(state)
        assert result["current_stage"] == "S8"

    def test_s8_to_done(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S8"
        result = _advance_to_next_stage(state)
        assert result["current_stage"] == "done"
        assert result["current_phase"] == "done"

    def test_done_stays_done(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "done"
        result = _advance_to_next_stage(state)
        assert result["current_stage"] == "done"

    def test_resets_retry_counts_for_next_stage(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["retry_counts"] = {"S2_validate": 2, "S3_audit": 1}
        result = _advance_to_next_stage(state)
        # 推进到 S2，只重置 S2_* 的计数
        assert result["retry_counts"]["S2_validate"] == 0
        # S3 的计数不受影响
        assert result["retry_counts"]["S3_audit"] == 1


class TestShouldIntervene:
    """测试人工介入判断"""

    def test_intervene_when_flag_set(self):
        state = create_initial_state("test", "2026-05-29")
        state["next_action"] = "intervene"
        assert should_intervene(state) == "intervene"

    def test_continue_when_no_flag(self):
        state = create_initial_state("test", "2026-05-29")
        state["next_action"] = "continue"
        assert should_intervene(state) == "continue"


class TestRouteAfterValidate:
    """测试校验后路由（stage_nodes 版本）"""

    def test_retry_when_validation_fails(self):
        state = create_initial_state("test", "2026-05-29")
        state["next_action"] = "retry"
        assert route_after_validate(state) == "retry"

    def test_audit_when_stage_needs_audit(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["current_phase"] = StagePhase.AUDIT.value
        state["next_action"] = "continue"
        assert route_after_validate(state) == "audit"

    def test_advance_when_no_audit_needed(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S4"
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "continue"
        assert route_after_validate(state) == "advance"


class TestGraphRouteAfterValidate:
    """测试图级路由函数"""

    def test_retry_when_next_action_is_retry(self):
        state = create_initial_state("test", "2026-05-29")
        state["next_action"] = "retry"
        assert _route_after_validate(state) == "retry"

    def test_done_when_stage_is_done(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "done"
        state["next_action"] = "continue"
        assert _route_after_validate(state) == "done"

    def test_audit_for_s1_with_audit_phase(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["current_phase"] = StagePhase.AUDIT.value
        state["next_action"] = "continue"
        assert _route_after_validate(state) == "audit"

    def test_execute_for_s4_no_audit(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S4"
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "continue"
        assert _route_after_validate(state) == "execute"

    def test_audit_for_s7(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S7"
        state["current_phase"] = StagePhase.AUDIT.value
        state["next_action"] = "continue"
        assert _route_after_validate(state) == "audit"

    def test_execute_for_s8_no_audit(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S8"
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "continue"
        assert _route_after_validate(state) == "execute"


class TestGraphRouteAfterAudit:
    """测试审核后路由"""

    def test_retry_when_next_action_is_retry(self):
        state = create_initial_state("test", "2026-05-29")
        state["next_action"] = "retry"
        assert _route_after_audit(state) == "retry"

    def test_total_audit_for_s5(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S5"
        state["next_action"] = "continue"
        assert _route_after_audit(state) == "total_audit"

    def test_execute_for_s1(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["next_action"] = "continue"
        assert _route_after_audit(state) == "execute"

    def test_execute_for_s7(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S7"
        state["next_action"] = "continue"
        assert _route_after_audit(state) == "execute"


class TestRouteAfterTotalAudit:
    """测试总审核后路由"""

    def test_retry_on_failure(self):
        state = create_initial_state("test", "2026-05-29")
        state["next_action"] = "retry"
        assert _route_after_total_audit(state) == "retry"

    def test_execute_on_success(self):
        state = create_initial_state("test", "2026-05-29")
        state["next_action"] = "continue"
        assert _route_after_total_audit(state) == "execute"


class TestRouteAfterRetry:
    """测试重试处理后路由"""

    def test_intervention_when_max_retries_exceeded(self):
        state = create_initial_state("test", "2026-05-29")
        state["next_action"] = "intervene"
        assert _route_after_retry(state) == "intervention"

    def test_execute_when_can_retry(self):
        state = create_initial_state("test", "2026-05-29")
        state["next_action"] = "continue"
        assert _route_after_retry(state) == "execute"


class TestIsDone:
    """测试完成判断"""

    def test_done_when_stage_is_done(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "done"
        assert is_done(state) == "done"

    def test_continue_when_not_done(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        assert is_done(state) == "continue"
