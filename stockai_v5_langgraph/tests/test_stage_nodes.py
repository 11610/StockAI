"""
测试 Stage 节点核心逻辑
验证 execute、validate、audit、total_audit 等节点的行为
"""

import pytest
from orchestrator.state import (
    create_initial_state,
    StagePhase,
    StageStatus,
    ValidationStatus,
)
from orchestrator.nodes.stage_nodes import (
    init_node,
    execute_node,
    validate_node,
    audit_node,
    total_audit_node,
    retry_handler_node,
    intervention_node,
    done_node,
    _build_execution_context,
    _mock_stage_result,
    set_validation_components,
)
from validation.engine import ValidationEngine, StageAuditor, TotalAuditor


class TestInitNode:
    """测试初始化节点"""

    def test_sets_s1_stage(self):
        state = create_initial_state("test", "2026-05-29")
        result = init_node(state)
        assert result["current_stage"] == "S1"
        assert result["current_phase"] == StagePhase.EXECUTE.value
        assert result["status"] == StageStatus.RUNNING.value
        assert result["next_action"] == "continue"

    def test_logs_pipeline_start(self):
        state = create_initial_state("test", "2026-05-29")
        result = init_node(state)
        assert len(result["execution_log"]) > 0
        assert result["execution_log"][0]["action"] == "pipeline_start"


class TestExecuteNode:
    """测试执行节点"""

    def test_executes_s1_and_stores_product(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        result = execute_node(state)
        assert "S1" in result["products"]
        assert result["products"]["S1"]["stage"] == "S1"
        assert result["current_phase"] == StagePhase.VALIDATE.value

    def test_executes_s2_with_upstream_s1(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S2"
        state["products"]["S1"] = {"direction": "bullish", "position_coeff": 0.7}
        result = execute_node(state)
        assert "S2" in result["products"]
        assert result["current_phase"] == StagePhase.VALIDATE.value

    def test_executes_s8_final_stage(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S8"
        result = execute_node(state)
        assert "S8" in result["products"]
        assert result["products"]["S8"]["report_path"] is not None

    def test_skips_when_stage_is_done(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "done"
        state["current_phase"] = "execute"
        result = execute_node(state)
        assert result["current_phase"] == "done"

    def test_logs_execute_start_and_complete(self):
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        result = execute_node(state)
        actions = [e["action"] for e in result["execution_log"]]
        assert "execute_start" in actions
        assert "execute_complete" in actions


class TestBuildExecutionContext:
    """测试执行上下文构建"""

    def test_injects_upstream_for_s2(self):
        state = create_initial_state("test", "2026-05-29")
        state["products"]["S1"] = {"direction": "bullish"}
        ctx = _build_execution_context(state, "S2")
        assert "S1" in ctx["upstream_products"]

    def test_injects_multiple_upstream_for_s3(self):
        state = create_initial_state("test", "2026-05-29")
        state["products"]["S1"] = {"direction": "bullish"}
        state["products"]["S2"] = {"top_sectors": ["科技"]}
        ctx = _build_execution_context(state, "S3")
        assert "S1" in ctx["upstream_products"]
        assert "S2" in ctx["upstream_products"]

    def test_injects_audit_feedback(self):
        state = create_initial_state("test", "2026-05-29")
        state["audit_feedback"]["S1"] = "需要修正方向"
        ctx = _build_execution_context(state, "S1")
        assert ctx["audit_feedback"] == "需要修正方向"

    def test_injects_total_audit_feedback(self):
        state = create_initial_state("test", "2026-05-29")
        state["total_audit_target"] = "S2"
        state["audit_feedback"]["S2"] = "板块不匹配"
        ctx = _build_execution_context(state, "S2")
        assert "total_audit_feedback" in ctx
        assert ctx["total_audit_feedback"] == "板块不匹配"
        assert state["total_audit_target"] is None

    def test_no_upstream_for_s1(self):
        state = create_initial_state("test", "2026-05-29")
        ctx = _build_execution_context(state, "S1")
        assert ctx["upstream_products"] == {}


class TestMockStageResult:
    """测试模拟 Stage 结果"""

    def test_s1_has_required_fields(self):
        state = create_initial_state("test", "2026-05-29")
        result = _mock_stage_result("S1", state)
        assert result["direction"] in ["bullish", "bearish", "neutral"]
        assert 0 <= result["position_coeff"] <= 1
        assert result["verify_level"] == "L1"

    def test_s3_has_stocks(self):
        state = create_initial_state("test", "2026-05-29")
        result = _mock_stage_result("S3", state)
        assert "stocks" in result
        assert len(result["stocks"]) > 0
        assert "code" in result["stocks"][0]

    def test_s5_has_audit_fields(self):
        state = create_initial_state("test", "2026-05-29")
        result = _mock_stage_result("S5", state)
        assert "audit_passed" in result
        assert "cross_stage_consistent" in result

    def test_s7_has_backtest_fields(self):
        state = create_initial_state("test", "2026-05-29")
        result = _mock_stage_result("S7", state)
        assert "backtest_result" in result
        assert "backtest_passed" in result

    def test_s8_has_report_fields(self):
        state = create_initial_state("test", "2026-05-29")
        result = _mock_stage_result("S8", state)
        assert "report_path" in result
        assert "report_summary" in result

    def test_unknown_stage_returns_basic(self):
        state = create_initial_state("test", "2026-05-29")
        result = _mock_stage_result("S99", state)
        assert result["stage"] == "S99"


class TestValidateNode:
    """测试校验节点"""

    def test_pass_and_advance_for_s4(self):
        set_validation_components(ValidationEngine(), None, None, 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S4"
        state["products"]["S4"] = {
            "stage": "S4",
            "date": "2026-05-29",
            "calc_results": {"DCF": 100},
            "calc_passed": True,
            "verify_level": "L1",
        }
        result = validate_node(state)
        assert result["last_validation_status"] == "pass"
        assert result["current_stage"] == "S6"  # S4 -> S6

    def test_pass_and_audit_for_s1(self):
        set_validation_components(ValidationEngine(), None, None, 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["products"]["S1"] = {
            "stage": "S1",
            "date": "2026-05-29",
            "direction": "bullish",
            "position_coeff": 0.7,
            "macro_score": 75,
            "core_conclusion": "测试",
            "verify_level": "L1",
        }
        result = validate_node(state)
        assert result["last_validation_status"] == "pass"
        assert result["current_phase"] == StagePhase.AUDIT.value

    def test_fail_and_retry(self):
        set_validation_components(ValidationEngine(), None, None, 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["products"]["S1"] = {
            "stage": "S1",
            "direction": "invalid",
        }
        result = validate_node(state)
        assert result["last_validation_status"] == "fail"
        assert result["next_action"] == "retry"

    def test_no_engine_defaults_pass(self):
        set_validation_components(None, None, None, 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S4"
        state["products"]["S4"] = {"stage": "S4", "date": "2026-05-29"}
        result = validate_node(state)
        assert result["last_validation_status"] == "pass"


class TestAuditNode:
    """测试审核节点"""

    def test_pass_and_advance_s1_to_s2(self):
        set_validation_components(None, StageAuditor(), None, 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["products"]["S1"] = {"direction": "bullish"}
        result = audit_node(state)
        assert result["last_audit_status"] == "pass"
        assert result["current_stage"] == "S2"

    def test_pass_and_advance_s3_to_s4(self):
        set_validation_components(None, StageAuditor(), None, 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S3"
        state["products"]["S3"] = {"stocks": [], "count": 0}
        result = audit_node(state)
        assert result["current_stage"] == "S4"

    def test_fail_sets_feedback_and_retry(self):
        # 创建一个总是失败的 auditor
        class FailingAuditor:
            async def audit(self, product, stage, upstream):
                from orchestrator.state import GateResult, ValidationStatus
                return GateResult(
                    status=ValidationStatus.FAIL,
                    stage=stage,
                    tier="audit",
                    score=30,
                    feedback="逻辑有问题",
                    errors=["逻辑一致性不足"],
                )

        set_validation_components(None, FailingAuditor(), None, 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        state["products"]["S1"] = {"direction": "bullish"}
        result = audit_node(state)
        assert result["next_action"] == "retry"
        assert "S1" in result["audit_feedback"]
        assert result["audit_feedback"]["S1"] == "逻辑有问题"

    def test_no_engine_defaults_pass(self):
        set_validation_components(None, None, None, 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S1"
        result = audit_node(state)
        assert result["last_audit_status"] == "pass"


class TestTotalAuditNode:
    """测试总审核节点"""

    def test_pass_and_advance_to_s8(self):
        set_validation_components(None, None, TotalAuditor(), 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S5"
        state["products"]["S1"] = {"direction": "bullish", "position_coeff": 0.7}
        state["products"]["S2"] = {"top_sectors": ["科技", "消费"]}
        state["products"]["S3"] = {"stocks": [{"code": "600519", "sector": "科技"}]}
        state["products"]["S7"] = {"backtest_passed": True}
        result = total_audit_node(state)
        assert result["last_audit_status"] == "pass"
        assert result["current_stage"] == "S8"
        assert "S5" in result["products"]
        assert result["products"]["S5"]["audit_passed"] is True

    def test_fail_backtracks_to_problem_stage(self):
        set_validation_components(None, None, TotalAuditor(), 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S5"
        state["products"]["S1"] = {"direction": "bearish", "position_coeff": 0.3}
        state["products"]["S2"] = {"top_sectors": ["科技", "医药", "消费", "金融", "能源"]}
        state["products"]["S3"] = {"stocks": [{"code": "600519", "sector": "消费"}]}
        state["products"]["S7"] = {"backtest_passed": True}
        result = total_audit_node(state)
        assert result["next_action"] == "retry"
        assert result["total_audit_target"] == "S2"
        assert result["current_stage"] == "S2"
        assert result["current_phase"] == StagePhase.EXECUTE.value

    def test_fail_s3_sector_mismatch(self):
        set_validation_components(None, None, TotalAuditor(), 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S5"
        state["products"]["S1"] = {"direction": "bullish"}
        state["products"]["S2"] = {"top_sectors": ["科技"]}
        state["products"]["S3"] = {"stocks": [{"code": "600519", "sector": "消费"}]}
        state["products"]["S7"] = {"backtest_passed": True}
        result = total_audit_node(state)
        assert result["next_action"] == "retry"
        assert result["total_audit_target"] == "S3"

    def test_saves_s5_product_even_on_failure(self):
        set_validation_components(None, None, TotalAuditor(), 3)
        state = create_initial_state("test", "2026-05-29")
        state["current_stage"] = "S5"
        state["products"]["S1"] = {"direction": "bearish"}
        state["products"]["S2"] = {"top_sectors": ["科技"] * 5}
        state["products"]["S3"] = {"stocks": []}
        state["products"]["S7"] = {"backtest_passed": True}
        result = total_audit_node(state)
        assert "S5" in result["products"]
        assert result["products"]["S5"]["audit_passed"] is False


class TestDoneNode:
    """测试完成节点"""

    def test_sets_done_state(self):
        state = create_initial_state("test", "2026-05-29")
        state["products"] = {"S1": {}, "S2": {}}
        result = done_node(state)
        assert result["current_stage"] == "done"
        assert result["current_phase"] == "done"
        assert result["status"] == StageStatus.COMPLETED.value
        assert result["next_action"] == "done"

    def test_logs_completion(self):
        state = create_initial_state("test", "2026-05-29")
        result = done_node(state)
        actions = [e["action"] for e in result["execution_log"]]
        assert "pipeline_complete" in actions
