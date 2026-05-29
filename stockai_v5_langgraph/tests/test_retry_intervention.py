"""
测试重试逻辑与人工介入
验证 max_retries=3 的边界行为
"""

import pytest
from orchestrator.state import create_initial_state, StagePhase, StageStatus
from orchestrator.nodes.stage_nodes import (
    retry_handler_node,
    intervention_node,
    set_validation_components,
)


class TestRetryHandlerNode:
    """测试重试处理节点"""

    def setup_method(self):
        set_validation_components(None, None, None, retries=3)

    def test_first_retry_increments_count_and_returns_execute(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "retry"
        result = retry_handler_node(state)
        assert result["retry_counts"]["S1_validate"] == 1
        assert result["current_phase"] == StagePhase.EXECUTE.value
        assert result["next_action"] == "continue"

    def test_second_retry_increments_count(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "retry"
        state["retry_counts"]["S1_validate"] = 1
        result = retry_handler_node(state)
        assert result["retry_counts"]["S1_validate"] == 2

    def test_third_retry_increments_count(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "retry"
        state["retry_counts"]["S1_validate"] = 2
        result = retry_handler_node(state)
        assert result["retry_counts"]["S1_validate"] == 3

    def test_fourth_retry_triggers_intervention(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "retry"
        state["retry_counts"]["S1_validate"] = 3
        result = retry_handler_node(state)
        assert result["next_action"] == "intervene"
        assert result["status"] == StageStatus.WAITING_INTERVENTION.value

    def test_audit_failure_uses_different_retry_key(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["current_phase"] = StagePhase.AUDIT.value
        state["next_action"] = "retry"
        result = retry_handler_node(state)
        assert result["retry_counts"]["S1_audit"] == 1
        assert result["current_phase"] == StagePhase.EXECUTE.value

    def test_logs_retry_action(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S2"
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "retry"
        result = retry_handler_node(state)
        actions = [e["action"] for e in result["execution_log"]]
        assert "retry" in actions

    def test_logs_max_retry_exceeded(self):
        set_validation_components(None, None, None, retries=1)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S2"
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "retry"
        state["retry_counts"]["S2_validate"] = 1
        result = retry_handler_node(state)
        actions = [e["action"] for e in result["execution_log"]]
        assert "max_retry_exceeded" in actions

    def test_different_stages_have_independent_retry_counts(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S3"
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "retry"
        state["retry_counts"] = {"S1_validate": 2, "S2_audit": 1}
        result = retry_handler_node(state)
        assert result["retry_counts"]["S1_validate"] == 2
        assert result["retry_counts"]["S2_audit"] == 1
        assert result["retry_counts"]["S3_validate"] == 1


class TestInterventionNode:
    """测试人工介入节点"""

    def test_sets_waiting_status(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        result = intervention_node(state)
        assert result["status"] == StageStatus.WAITING_INTERVENTION.value

    def test_adds_pending_intervention(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S2"
        result = intervention_node(state)
        assert len(result["pending_interventions"]) == 1
        assert result["pending_interventions"][0]["stage"] == "S2"
        assert result["pending_interventions"][0]["status"] == "waiting"

    def test_logs_waiting_intervention(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S3"
        result = intervention_node(state)
        actions = [e["action"] for e in result["execution_log"]]
        assert "waiting_intervention" in actions


class TestRetryIntegration:
    """重试集成测试：模拟完整的重试链路"""

    def setup_method(self):
        set_validation_components(None, None, None, retries=3)

    def test_full_validate_retry_cycle(self):
        """模拟校验失败-重试-再失败-最终成功的完整链路"""
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"

        # 第1次执行后校验失败
        state["next_action"] = "retry"
        state = retry_handler_node(state)
        assert state["retry_counts"]["S1_validate"] == 1
        assert state["current_phase"] == StagePhase.EXECUTE.value

        # 第2次执行后校验失败
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "retry"
        state = retry_handler_node(state)
        assert state["retry_counts"]["S1_validate"] == 2

        # 第3次执行后校验通过
        state["current_phase"] = StagePhase.VALIDATE.value
        state["next_action"] = "continue"
        # 此时不应进入 retry_handler，而是进入 audit 或 advance
        # 验证 retry 计数保持为 2（没有增加）
        assert state["retry_counts"]["S1_validate"] == 2

    def test_max_retry_then_intervention(self):
        """模拟重试耗尽后进入人工介入"""
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["current_phase"] = StagePhase.AUDIT.value
        state["next_action"] = "retry"
        state["retry_counts"]["S1_audit"] = 3

        result = retry_handler_node(state)
        assert result["next_action"] == "intervene"
        assert result["status"] == StageStatus.WAITING_INTERVENTION.value

        # 进入人工介入节点
        result = intervention_node(result)
        assert result["status"] == StageStatus.WAITING_INTERVENTION.value
        assert len(result["pending_interventions"]) == 1
