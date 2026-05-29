"""TDD 测试：Eval 轨迹评估"""
from stockai_v5.tests.test_framework import TestSuite
from stockai_v5.eval.trajectory_evaluator import TrajectoryEvaluator


class TestTrajectoryEvaluator(TestSuite):
    """轨迹评估器单元测试"""

    def test_perfect_trajectory_passes(self):
        """完美执行路径 → 通过"""
        log = [
            {"stage": "S1", "action": "execute_start"},
            {"stage": "S1", "action": "validate_start"},
            {"stage": "S1", "action": "audit_start"},
            {"stage": "S1", "action": "audit_pass"},
            {"stage": "S2", "action": "execute_start"},
            {"stage": "S2", "action": "validate_start"},
            {"stage": "S2", "action": "audit_start"},
            {"stage": "S2", "action": "audit_pass"},
            {"stage": "S3", "action": "execute_start"},
            {"stage": "S3", "action": "validate_start"},
            {"stage": "S3", "action": "audit_start"},
            {"stage": "S3", "action": "audit_pass"},
            {"stage": "S4", "action": "execute_start"},
            {"stage": "S4", "action": "validate_start"},
            {"stage": "S4", "action": "validate_pass"},
            {"stage": "S6", "action": "execute_start"},
            {"stage": "S6", "action": "validate_start"},
            {"stage": "S6", "action": "validate_pass"},
            {"stage": "S7", "action": "execute_start"},
            {"stage": "S7", "action": "validate_start"},
            {"stage": "S7", "action": "audit_start"},
            {"stage": "S7", "action": "audit_pass"},
            {"stage": "S5", "action": "total_audit_start"},
            {"stage": "S5", "action": "total_audit_pass"},
            {"stage": "S8", "action": "execute_start"},
            {"stage": "S8", "action": "validate_start"},
            {"stage": "S8", "action": "validate_pass"},
        ]
        evaluator = TrajectoryEvaluator()
        result = evaluator.evaluate(log)
        assert result["passed"] is True
        assert result["metrics"]["retry_count"] == 0

    def test_wrong_stage_order_fails(self):
        """Stage 顺序错误 → 失败"""
        log = [
            {"stage": "S1", "action": "execute_start"},
            {"stage": "S3", "action": "execute_start"},  # 跳过了 S2
        ]
        evaluator = TrajectoryEvaluator()
        result = evaluator.evaluate(log)
        assert result["passed"] is False
        assert any("顺序异常" in i for i in result["issues"])

    def test_excessive_retries_fails(self):
        """同一 Stage 执行超过 2 次 → 失败"""
        log = [
            {"stage": "S1", "action": "execute_start"},
            {"stage": "S1", "action": "execute_start"},
            {"stage": "S1", "action": "execute_start"},
            {"stage": "S1", "action": "execute_start"},
        ]
        evaluator = TrajectoryEvaluator()
        result = evaluator.evaluate(log)
        assert result["passed"] is False
        assert any("稳定性问题" in i for i in result["issues"])

    def test_missing_validation_fails(self):
        """校验触发率不足 → 失败"""
        log = [
            {"stage": "S1", "action": "execute_start"},
            {"stage": "S2", "action": "execute_start"},
            # 没有 validate_start
        ]
        evaluator = TrajectoryEvaluator()
        result = evaluator.evaluate(log)
        assert result["passed"] is False
        assert any("校验触发率" in i for i in result["issues"])

    def test_multiple_interventions_fails(self):
        """多次人工介入 → 失败"""
        log = [
            {"stage": "S1", "action": "max_retry_exceeded"},
            {"stage": "S2", "action": "max_retry_exceeded"},
            {"stage": "S3", "action": "max_retry_exceeded"},
        ]
        evaluator = TrajectoryEvaluator()
        result = evaluator.evaluate(log)
        assert result["passed"] is False
        assert any("人工介入" in i for i in result["issues"])
