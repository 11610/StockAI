"""集成测试：端到端流水线"""
import asyncio
from stockai_v5.tests.test_framework import TestSuite
from stockai_v5.orchestrator.state import PipelineState, StageStatus, StagePhase
from stockai_v5.orchestrator.state_machine import StateMachine
from stockai_v5.validation.engine import ValidationEngine
from stockai_v5.validation.auditor import StageAuditor, TotalAuditor
from stockai_v5.orchestrator.handlers.stage_runner import StageRunners
from stockai_v5.eval.trajectory_evaluator import TrajectoryEvaluator


class TestIntegration(TestSuite):
    """端到端集成测试"""

    def _build_sm(self, state):
        """构建完整配置的状态机"""
        engine = ValidationEngine()
        engine.register_schema("S1", {"direction": str, "position_coeff": float})
        engine.register_schema("S2", {"top_sectors": list})
        engine.register_schema("S3", {"stocks": list})
        engine.register_schema("S4", {"target_prices": dict})
        engine.register_schema("S7", {"backtest_result": dict})

        return StateMachine(
            state=state,
            validation_engine=engine,
            stage_runners=StageRunners.get_all(),
            stage_auditors={
                "S1": StageAuditor("S1").audit,
                "S2": StageAuditor("S2").audit,
                "S3": StageAuditor("S3").audit,
                "S7": StageAuditor("S7").audit,
            },
            total_auditor=TotalAuditor().audit,
            max_retries=3
        )

    def test_full_pipeline_with_real_runners(self):
        """端到端：使用真实 StageRunners 运行完整流水线"""
        async def run():
            state = PipelineState(date="2026-05-29")
            sm = self._build_sm(state)
            final_state = await sm.run()

            assert final_state.status == StageStatus.COMPLETED
            assert final_state.current_stage == "done"

            # 验证所有产物
            assert "S1" in final_state.products
            assert "S2" in final_state.products
            assert "S3" in final_state.products
            assert "S4" in final_state.products
            assert "S6" in final_state.products
            assert "S7" in final_state.products
            assert "S8" in final_state.products

            # S7 包含优化建议
            assert "optimization_suggestions" in final_state.products["S7"]

            # 轨迹评估
            evaluator = TrajectoryEvaluator()
            eval_result = evaluator.evaluate(final_state.execution_log)
            assert eval_result["passed"] is True, f"轨迹问题: {eval_result['issues']}"

        asyncio.get_event_loop().run_until_complete(run())

    def test_pipeline_with_audit_feedback_loop(self):
        """集成：审核失败 → 反馈注入 → 修正 → 通过"""
        async def run():
            call_count = [0]

            async def failing_s1_runner(ctx):
                call_count[0] += 1
                # 第一次：数据不完整，审核会失败
                if call_count[0] == 1:
                    return {"direction": "bull", "position_coeff": 0.8}
                # 第二次：加入审核反馈要求的字段
                return {"direction": "bull", "position_coeff": 0.8, "macro_score": 75, "ppi_data": "included"}

            from stockai_v5.orchestrator.state import ValidationStatus
            from stockai_v5.validation.engine import AuditResult

            async def strict_s1_auditor_fixed(**kwargs):
                product = kwargs.get("product", {})
                if "macro_score" not in product:
                    return AuditResult(status=ValidationStatus.FAIL, feedback="缺少 macro_score")
                return AuditResult(status=ValidationStatus.PASS)

            state = PipelineState(date="2026-05-29")
            engine = ValidationEngine()
            engine.register_schema("S1", {"direction": str, "position_coeff": float})

            sm = StateMachine(
                state=state,
                validation_engine=engine,
                stage_runners={
                    "S1": failing_s1_runner,
                    "S2": StageRunners.s2_sector,
                    "S3": StageRunners.s3_stock,
                    "S4": StageRunners.s4_calc,
                    "S6": StageRunners.s6_fresh,
                    "S7": StageRunners.s7_backtest,
                    "S8": StageRunners.s8_report,
                },
                stage_auditors={
                    "S1": strict_s1_auditor_fixed,
                    "S2": StageAuditor("S2").audit,
                    "S3": StageAuditor("S3").audit,
                    "S7": StageAuditor("S7").audit,
                },
                total_auditor=TotalAuditor().audit,
                max_retries=3
            )

            final_state = await sm.run()
            assert final_state.status == StageStatus.COMPLETED
            # 验证 S1 被调用了 2 次（第一次失败，第二次带反馈成功）
            assert call_count[0] == 2
            # 验证第二次产物包含 macro_score
            assert "macro_score" in final_state.products["S1"]

        asyncio.get_event_loop().run_until_complete(run())

    def test_checkpoint_save_and_restore(self):
        """集成：checkpoint 保存和恢复"""
        async def run():
            from stockai_v5.agent_runtime.checkpoint import CheckpointManager
            import os

            # 使用临时目录
            mgr = CheckpointManager(base_dir="stockai_v5/data/test_checkpoint")

            # 创建状态
            state = PipelineState(pipeline_id="test-restore", date="2026-05-29")
            state.products["S1"] = {"direction": "bull"}
            state.products["S2"] = {"top_sectors": ["新能源"]}

            # 保存
            path = mgr.save(state)
            assert os.path.exists(path)

            # 恢复
            restored = mgr.load("test-restore")
            assert restored is not None
            assert restored.pipeline_id == "test-restore"
            assert restored.products["S1"]["direction"] == "bull"
            assert restored.products["S2"]["top_sectors"] == ["新能源"]

            # 清理
            mgr.delete("test-restore")

        asyncio.get_event_loop().run_until_complete(run())
