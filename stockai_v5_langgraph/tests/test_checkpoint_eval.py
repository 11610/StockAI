"""
测试 Checkpoint 管理与 Eval 评测
"""

import json
import os
import pytest
from pathlib import Path

from agent_runtime.checkpoint import CheckpointManager
from eval.evaluator import Evaluator, EvalReport
from orchestrator.state import create_initial_state


class TestCheckpointManager:
    """测试 Checkpoint 管理器"""

    def test_save_and_load(self, tmp_path):
        mgr = CheckpointManager(checkpoint_dir=str(tmp_path / "checkpoints"))
        state = create_initial_state("test-123", "2026-05-29")
        state["current_stage"] = "S3"
        state["products"]["S1"] = {"direction": "bullish"}

        path = mgr.save(state)
        assert Path(path).exists()

        loaded = mgr.load("test-123")
        assert loaded["pipeline_id"] == "test-123"
        assert loaded["current_stage"] == "S3"
        assert loaded["products"]["S1"]["direction"] == "bullish"

    def test_load_nonexistent_returns_none(self, tmp_path):
        mgr = CheckpointManager(checkpoint_dir=str(tmp_path / "checkpoints"))
        assert mgr.load("nonexistent") is None

    def test_list_checkpoints(self, tmp_path):
        mgr = CheckpointManager(checkpoint_dir=str(tmp_path / "checkpoints"))
        state1 = create_initial_state("pipeline-1", "2026-05-29")
        state2 = create_initial_state("pipeline-2", "2026-05-29")
        mgr.save(state1)
        mgr.save(state2)

        checkpoints = mgr.list_checkpoints()
        assert "pipeline-1" in checkpoints
        assert "pipeline-2" in checkpoints

    def test_delete_checkpoint(self, tmp_path):
        mgr = CheckpointManager(checkpoint_dir=str(tmp_path / "checkpoints"))
        state = create_initial_state("to-delete", "2026-05-29")
        mgr.save(state)
        assert mgr.exists("to-delete")

        mgr.delete("to-delete")
        assert not mgr.exists("to-delete")
        assert mgr.load("to-delete") is None

    def test_overwrite_existing(self, tmp_path):
        mgr = CheckpointManager(checkpoint_dir=str(tmp_path / "checkpoints"))
        state1 = create_initial_state("same-id", "2026-05-29")
        state1["current_stage"] = "S1"
        mgr.save(state1)

        state2 = create_initial_state("same-id", "2026-05-29")
        state2["current_stage"] = "S8"
        mgr.save(state2)

        loaded = mgr.load("same-id")
        assert loaded["current_stage"] == "S8"


class TestEvalReport:
    """测试 Eval 报告"""

    def test_report_initialization(self):
        report = EvalReport("pipeline-123")
        assert report.pipeline_id == "pipeline-123"
        assert report.total_score == 0.0
        assert report.trajectory_quality == "unknown"
        assert len(report.issues) == 0

    def test_report_to_dict(self):
        report = EvalReport("pipeline-123")
        report.total_score = 85.5
        report.dimensions = {"format_compliance": 90}
        report.trajectory_quality = "good"

        d = report.to_dict()
        assert d["pipeline_id"] == "pipeline-123"
        assert d["total_score"] == 85.5
        assert d["trajectory_quality"] == "good"
        assert "generated_at" in d


class TestEvaluator:
    """测试 Eval 评测器"""

    @pytest.fixture
    def evaluator(self, tmp_path):
        return Evaluator()

    @pytest.fixture
    def complete_state(self):
        state = create_initial_state("eval-test", "2026-05-29")
        state["current_stage"] = "done"
        state["status"] = "completed"
        state["products"] = {
            "S1": {
                "direction": "bullish",
                "position_coeff": 0.7,
                "macro_score": 75,
                "core_conclusion": "测试宏观",
            },
            "S2": {"top_sectors": ["科技"], "candidates": [{"code": "600519"}]},
            "S3": {"stocks": [{"code": "600519", "pe": 28}], "count": 1},
            "S4": {"calc_results": {"DCF": 1800}, "calc_passed": True},
            "S5": {"audit_passed": True, "cross_stage_consistent": True},
            "S6": {"audit_result": "通过", "issues_found": []},
            "S7": {"backtest_passed": True, "backtest_result": {"sharpe": 1.2}},
            "S8": {"report_path": "/path", "report_summary": "推荐茅台"},
        }
        state["execution_log"] = [
            {"stage": "S1", "action": "execute_start"},
            {"stage": "S1", "action": "validate_complete"},
            {"stage": "S1", "action": "audit_complete"},
            {"stage": "S2", "action": "execute_start"},
            {"stage": "S2", "action": "validate_complete"},
            {"stage": "S2", "action": "audit_complete"},
            {"stage": "S3", "action": "execute_start"},
            {"stage": "S3", "action": "validate_complete"},
            {"stage": "S3", "action": "audit_complete"},
            {"stage": "S4", "action": "execute_start"},
            {"stage": "S4", "action": "validate_complete"},
            {"stage": "S6", "action": "execute_start"},
            {"stage": "S6", "action": "validate_complete"},
            {"stage": "S7", "action": "execute_start"},
            {"stage": "S7", "action": "validate_complete"},
            {"stage": "S7", "action": "audit_complete"},
            {"stage": "S5", "action": "total_audit_complete"},
            {"stage": "S8", "action": "execute_start"},
            {"stage": "S8", "action": "validate_complete"},
        ]
        state["gate_results"] = [
            {"stage": "S1", "status": "pass", "tier": "L1"},
            {"stage": "S2", "status": "pass", "tier": "L1"},
            {"stage": "S3", "status": "pass", "tier": "L1"},
        ]
        return state

    @pytest.mark.asyncio
    async def test_evaluate_complete_pipeline(self, evaluator, complete_state):
        report = await evaluator.evaluate(complete_state)
        assert report.total_score > 0
        assert report.trajectory_quality in ["excellent", "good", "acceptable", "degraded"]
        assert len(report.dimensions) == 6
        assert "format_compliance" in report.dimensions
        assert "data_completeness" in report.dimensions
        assert "trajectory_compliance" in report.dimensions
        assert "efficiency" in report.dimensions

    @pytest.mark.asyncio
    async def test_detects_missing_products(self, evaluator):
        state = create_initial_state("eval-test", "2026-05-29")
        state["products"] = {"S1": {"direction": "bullish"}}
        report = await evaluator.evaluate(state)
        assert any("缺少 S" in issue for issue in report.issues)

    @pytest.mark.asyncio
    async def test_detects_failed_gates(self, evaluator):
        state = create_initial_state("eval-test", "2026-05-29")
        state["gate_results"] = [
            {"stage": "S1", "status": "fail", "tier": "L1", "errors": ["缺少字段"]},
        ]
        report = await evaluator.evaluate(state)
        assert any("校验失败" in issue for issue in report.issues)

    @pytest.mark.asyncio
    async def test_efficiency_score_no_retries(self, evaluator, complete_state):
        report = await evaluator.evaluate(complete_state)
        # 无重试时效率应为 100%
        assert report.dimensions["efficiency"] == 100.0

    @pytest.mark.asyncio
    async def test_efficiency_score_with_retries(self, evaluator, complete_state):
        complete_state["execution_log"].extend([
            {"stage": "S3", "action": "retry"},
            {"stage": "S3", "action": "retry"},
        ])
        report = await evaluator.evaluate(complete_state)
        # 有重试时效率应下降
        assert report.dimensions["efficiency"] < 100.0

    @pytest.mark.asyncio
    async def test_saves_report_to_file(self, evaluator, complete_state, tmp_path):
        evaluator.eval_dir = tmp_path / "eval"
        evaluator.eval_dir.mkdir(exist_ok=True)
        report = await evaluator.evaluate(complete_state)

        report_file = evaluator.eval_dir / f"{complete_state['pipeline_id']}_report.json"
        assert report_file.exists()

        with open(report_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        assert data["pipeline_id"] == complete_state["pipeline_id"]
        assert data["total_score"] == report.total_score

    @pytest.mark.asyncio
    async def test_format_score_with_complete_products(self, evaluator, complete_state):
        report = await evaluator.evaluate(complete_state)
        # 所有产物完整，格式分应较高
        assert report.dimensions["format_compliance"] >= 80

    @pytest.mark.asyncio
    async def test_format_score_with_incomplete_products(self, evaluator):
        state = create_initial_state("eval-test", "2026-05-29")
        state["products"] = {
            "S1": {"direction": "bullish"},  # 缺少 position_coeff, macro_score, core_conclusion
        }
        report = await evaluator.evaluate(state)
        # 产物不完整，格式分应较低
        assert report.dimensions["format_compliance"] < 100

    @pytest.mark.asyncio
    async def test_trajectory_excellent_when_perfect(self, evaluator, complete_state):
        report = await evaluator.evaluate(complete_state)
        assert report.trajectory_quality == "excellent"

    @pytest.mark.asyncio
    async def test_trajectory_degraded_when_many_issues(self, evaluator, complete_state):
        # 制造足够多的问题：顺序异常 + 重试过多 + 人工介入
        complete_state["execution_log"] = [
            {"stage": "S1", "action": "execute_start"},
            {"stage": "S1", "action": "validate_complete"},
            {"stage": "S1", "action": "audit_complete"},
            {"stage": "S3", "action": "execute_start"},  # 顺序异常：S2 缺失
            {"stage": "S3", "action": "validate_complete"},
            {"stage": "S3", "action": "audit_complete"},
            {"stage": "S1", "action": "retry"},
            {"stage": "S1", "action": "retry"},
            {"stage": "S1", "action": "retry"},
            {"stage": "S1", "action": "retry"},
            {"stage": "S1", "action": "retry"},
            {"stage": "S1", "action": "retry"},
        ]
        # 人工介入降低 path_quality
        complete_state["pending_interventions"] = [
            {"stage": "S1", "status": "waiting"},
            {"stage": "S2", "status": "waiting"},
        ]
        report = await evaluator.evaluate(complete_state)
        assert report.trajectory_quality == "degraded"
