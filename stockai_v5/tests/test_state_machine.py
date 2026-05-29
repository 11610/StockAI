"""TDD 测试：StateMachine 手写状态机"""
import asyncio
from stockai_v5.tests.test_framework import TestSuite
from stockai_v5.orchestrator.state import PipelineState, StagePhase, StageStatus
from stockai_v5.orchestrator.state_machine import StateMachine
from stockai_v5.validation.engine import ValidationEngine, ValidationStatus, AuditResult, ValidationResult


class TestStateMachine(TestSuite):
    """StateMachine 单元测试"""

    def _make_sm(self, state=None, runners=None, auditors=None, total_auditor=None):
        """辅助方法：创建状态机实例"""
        state = state or PipelineState()
        engine = ValidationEngine()
        # 默认注册 S1-S8 的 Schema
        engine.register_schema("S1", {"direction": str, "position_coeff": float})
        engine.register_schema("S3", {"stocks": list})
        engine.register_schema("S4", {"target_prices": dict})
        engine.register_schema("S7", {"backtest_result": dict})
        return StateMachine(
            state=state,
            validation_engine=engine,
            stage_runners=runners or {},
            stage_auditors=auditors or {},
            total_auditor=total_auditor,
            max_retries=3
        )

    def test_s1_execute_validate_audit_pass(self):
        """S1: EXECUTE→VALIDATE→AUDIT 全通过 → 进入 S2"""
        async def run():
            state = PipelineState()
            runner_calls = []
            auditor_calls = []

            async def s1_runner(ctx):
                runner_calls.append(ctx)
                return {"direction": "bull", "position_coeff": 0.8}

            async def s1_auditor(**kwargs):
                auditor_calls.append(kwargs)
                return AuditResult(status=ValidationStatus.PASS)

            sm = self._make_sm(
                state=state,
                runners={"S1": s1_runner},
                auditors={"S1": s1_auditor}
            )

            # 只执行一步：S1.EXECUTE
            await sm._phase_execute("S1")
            assert state.current_phase == StagePhase.VALIDATE
            assert state.products["S1"]["direction"] == "bull"

            # S1.VALIDATE
            await sm._phase_validate("S1")
            assert state.current_phase == StagePhase.AUDIT

            # S1.AUDIT
            await sm._phase_audit("S1")
            assert state.current_stage == "S2"
            assert state.current_phase == StagePhase.EXECUTE

        asyncio.get_event_loop().run_until_complete(run())

    def test_s1_validate_fail_then_retry(self):
        """S1 校验失败 → 重试 → 通过"""
        async def run():
            state = PipelineState()
            call_count = [0]

            async def s1_runner(ctx):
                call_count[0] += 1
                # 第一次返回无效产物，第二次返回有效产物
                if call_count[0] == 1:
                    return {"direction": "bull"}  # 缺少 position_coeff
                return {"direction": "bull", "position_coeff": 0.8}

            async def s1_auditor(**kwargs):
                return AuditResult(status=ValidationStatus.PASS)

            sm = self._make_sm(
                state=state,
                runners={"S1": s1_runner},
                auditors={"S1": s1_auditor}
            )

            # 第一次执行 + 校验（失败）→ 回到 EXECUTE
            await sm._phase_execute("S1")
            await sm._phase_validate("S1")
            assert state.current_phase == StagePhase.EXECUTE
            assert state.get_retry_count("S1", StagePhase.VALIDATE) == 1

            # 第二次执行 + 校验（通过）→ AUDIT
            await sm._phase_execute("S1")
            await sm._phase_validate("S1")
            assert state.current_phase == StagePhase.AUDIT
            assert call_count[0] == 2

        asyncio.get_event_loop().run_until_complete(run())

    def test_s1_audit_fail_feedback_injected(self):
        """S1 审核失败 → 反馈注入 → 重试 → 通过"""
        async def run():
            state = PipelineState()
            auditor_calls = [0]
            received_contexts = []

            async def s1_runner(ctx):
                received_contexts.append(dict(ctx))
                # 第二次执行应该收到审核反馈
                if "audit_feedback" in ctx:
                    return {"direction": "bull", "position_coeff": 0.8, "ppi_data": "included"}
                return {"direction": "bull", "position_coeff": 0.8}

            async def s1_auditor(**kwargs):
                auditor_calls[0] += 1
                if auditor_calls[0] == 1:
                    return AuditResult(
                        status=ValidationStatus.FAIL,
                        feedback="缺少 PPI 数据支撑"
                    )
                return AuditResult(status=ValidationStatus.PASS)

            sm = self._make_sm(
                state=state,
                runners={"S1": s1_runner},
                auditors={"S1": s1_auditor}
            )

            # 第一轮：EXECUTE → VALIDATE → AUDIT(失败) → 回到 EXECUTE
            await sm._phase_execute("S1")
            await sm._phase_validate("S1")
            await sm._phase_audit("S1")
            assert state.current_phase == StagePhase.EXECUTE
            assert state.audit_feedback.get("S1") == "缺少 PPI 数据支撑"

            # 第二轮：EXECUTE（应注入反馈）→ VALIDATE → AUDIT(通过)
            await sm._phase_execute("S1")
            # 验证第二次 runner 收到的 context 包含审核反馈
            assert len(received_contexts) == 2
            assert "audit_feedback" in received_contexts[1]
            assert received_contexts[1]["audit_feedback"] == "缺少 PPI 数据支撑"
            await sm._phase_validate("S1")
            await sm._phase_audit("S1")
            assert state.current_stage == "S2"

        asyncio.get_event_loop().run_until_complete(run())

    def test_s4_validate_only_no_audit(self):
        """S4 只有 EXECUTE→VALIDATE，无 AUDIT"""
        async def run():
            state = PipelineState(current_stage="S4", current_phase=StagePhase.EXECUTE)

            async def s4_runner(ctx):
                return {"target_prices": {"000001": 15.5}}

            sm = self._make_sm(
                state=state,
                runners={"S4": s4_runner}
            )

            await sm._phase_execute("S4")
            assert state.current_phase == StagePhase.VALIDATE

            await sm._phase_validate("S4")
            # S4 无 AUDIT，直接进入 S6
            assert state.current_stage == "S6"
            assert state.current_phase == StagePhase.EXECUTE

        asyncio.get_event_loop().run_until_complete(run())

    def test_s5_total_audit_after_s7(self):
        """S5 在 S7 之后执行 TOTAL_AUDIT，审核四阶段一致性"""
        async def run():
            state = PipelineState(current_stage="S5", current_phase=StagePhase.TOTAL_AUDIT)
            state.products = {
                "S1": {"direction": "bull", "position_coeff": 0.8},
                "S2": {"top_sectors": ["新能源"]},
                "S3": {"stocks": [{"code": "000001"}]},
                "S7": {"backtest_result": {"sharpe": 1.2}, "model_params": {"threshold": 0.5}}
            }

            async def total_auditor(products):
                assert "S1" in products
                assert "S7" in products
                return AuditResult(status=ValidationStatus.PASS)

            sm = self._make_sm(state=state, total_auditor=total_auditor)
            await sm._phase_total_audit()
            assert state.current_stage == "S8"
            assert state.current_phase == StagePhase.EXECUTE

        asyncio.get_event_loop().run_until_complete(run())

    def test_s5_total_audit_fail_locates_stage(self):
        """S5 审核失败定位问题 Stage 并返回重试"""
        async def run():
            state = PipelineState(current_stage="S5", current_phase=StagePhase.TOTAL_AUDIT)
            state.products = {
                "S1": {"direction": "bear"},
                "S2": {"top_sectors": ["高β板块"]},
                "S3": {"stocks": []},
                "S7": {"backtest_result": {}}
            }

            async def total_auditor(products):
                return AuditResult(
                    status=ValidationStatus.FAIL,
                    problem_stage="S2",
                    feedback="S1建议减仓但S2选了高β板块"
                )

            sm = self._make_sm(state=state, total_auditor=total_auditor)
            await sm._phase_total_audit()
            assert state.current_stage == "S2"
            assert state.current_phase == StagePhase.EXECUTE
            assert state.audit_feedback["S2"] == "S1建议减仓但S2选了高β板块"

        asyncio.get_event_loop().run_until_complete(run())

    def test_max_retry_reached_intervention(self):
        """重试达到上限 3 次 → WAITING_INTERVENTION"""
        async def run():
            state = PipelineState()
            state.retry_counts["S1_validate"] = 3
            state.current_phase = StagePhase.VALIDATE

            sm = self._make_sm(state=state)
            result = ValidationResult(status=ValidationStatus.FAIL, errors=["test"])
            await sm._handle_failure("S1", "validate", result)
            assert state.status == StageStatus.WAITING_INTERVENTION
            assert state.current_stage == "interrupt"

        asyncio.get_event_loop().run_until_complete(run())

    def test_full_pipeline_end_to_end(self):
        """端到端：S1→S2→S3→S4→S6→S7→S5→S8 完整流水线"""
        async def run():
            state = PipelineState()

            async def s1_runner(ctx):
                return {"direction": "bull", "position_coeff": 0.8, "macro_score": 75}
            async def s2_runner(ctx):
                return {"top_sectors": ["新能源", "AI"], "sector_scores": {"新能源": 85}}
            async def s3_runner(ctx):
                return {"stocks": [{"code": "000001", "name": "平安", "sector": "金融"}]}
            async def s4_runner(ctx):
                return {"target_prices": {"000001": 15.5}}
            async def s6_runner(ctx):
                return {"fresh_context_check": "passed"}
            async def s7_runner(ctx):
                return {"backtest_result": {"sharpe": 1.2}, "model_params": {"threshold": 0.5}, "optimization_suggestions": {"prompt": "优化建议"}}
            async def s8_runner(ctx):
                return {"report_path": "reports/2026-05-29/daily.md"}

            async def pass_auditor(**kwargs):
                return AuditResult(status=ValidationStatus.PASS)

            async def pass_total_auditor(products):
                return AuditResult(status=ValidationStatus.PASS)

            sm = self._make_sm(
                state=state,
                runners={
                    "S1": s1_runner, "S2": s2_runner, "S3": s3_runner,
                    "S4": s4_runner, "S6": s6_runner, "S7": s7_runner,
                    "S8": s8_runner
                },
                auditors={
                    "S1": pass_auditor, "S2": pass_auditor,
                    "S3": pass_auditor, "S7": pass_auditor
                },
                total_auditor=pass_total_auditor
            )

            final_state = await sm.run()
            assert final_state.status == StageStatus.COMPLETED
            assert final_state.current_stage == "done"

            # 验证所有产物都存在
            for stage in ["S1", "S2", "S3", "S4", "S6", "S7", "S8"]:
                assert stage in final_state.products, f"Stage {stage} 产物缺失"

            # 验证执行日志包含所有 Stage
            stages_in_log = set(e["stage"] for e in final_state.execution_log)
            assert "S1" in stages_in_log
            assert "S8" in stages_in_log

            # 验证轨迹：没有重试
            retry_logs = [e for e in final_state.execution_log if e["action"] == "retry"]
            assert len(retry_logs) == 0

        asyncio.get_event_loop().run_until_complete(run())

    def test_stage_order_correctness(self):
        """状态机严格按 S1→S2→S3→S4→S6→S7→S5→S8 顺序执行"""
        async def run():
            state = PipelineState()
            execution_order = []

            async def make_runner(stage_name):
                async def runner(ctx):
                    execution_order.append(stage_name)
                    return {"stage": stage_name}
                return runner

            async def pass_auditor(**kwargs):
                return AuditResult(status=ValidationStatus.PASS)

            async def pass_total(products):
                return AuditResult(status=ValidationStatus.PASS)

            runners = {s: await make_runner(s) for s in ["S1", "S2", "S3", "S4", "S6", "S7", "S8"]}
            # make_runner 是同步的，上面写法有问题，修正：
            runners = {}
            for s in ["S1", "S2", "S3", "S4", "S6", "S7", "S8"]:
                runners[s] = (lambda name: lambda ctx: execution_order.append(name) or {"stage": name})(s)

            # 需要真正的 async runner，返回符合 Schema 的产物
            async def s1_runner(ctx):
                execution_order.append("S1")
                return {"direction": "bull", "position_coeff": 0.8, "macro_score": 75}
            async def s2_runner(ctx):
                execution_order.append("S2")
                return {"top_sectors": ["新能源"], "sector_scores": {"新能源": 85}}
            async def s3_runner(ctx):
                execution_order.append("S3")
                return {"stocks": [{"code": "000001", "name": "平安"}]}
            async def s4_runner(ctx):
                execution_order.append("S4")
                return {"target_prices": {"000001": 15.5}}
            async def s6_runner(ctx):
                execution_order.append("S6")
                return {"fresh_context_check": "passed"}
            async def s7_runner(ctx):
                execution_order.append("S7")
                return {"backtest_result": {"sharpe": 1.2}, "model_params": {"threshold": 0.5}}
            async def s8_runner(ctx):
                execution_order.append("S8")
                return {"report_path": "reports/2026-05-29/daily.md"}

            sm = self._make_sm(
                state=state,
                runners={
                    "S1": s1_runner, "S2": s2_runner, "S3": s3_runner,
                    "S4": s4_runner, "S6": s6_runner, "S7": s7_runner, "S8": s8_runner
                },
                auditors={"S1": pass_auditor, "S2": pass_auditor, "S3": pass_auditor, "S7": pass_auditor},
                total_auditor=pass_total
            )

            await sm.run()
            assert execution_order == ["S1", "S2", "S3", "S4", "S6", "S7", "S8"]

        asyncio.get_event_loop().run_until_complete(run())

    def test_intervention_continue(self):
        """人工介入：continue 从断点恢复"""
        async def run():
            state = PipelineState()
            state.status = StageStatus.WAITING_INTERVENTION
            state.current_stage = "interrupt"
            state.interrupted_stage = "S2"
            state.execution_log.append({"stage": "S2", "action": "audit_fail"})

            sm = self._make_sm(state=state)
            sm.submit_intervention("continue")
            assert state.status == StageStatus.RUNNING
            assert state.current_stage == "S2"
            assert state.current_phase == StagePhase.EXECUTE

        asyncio.get_event_loop().run_until_complete(run())

    def test_intervention_abort(self):
        """人工介入：abort 终止流水线"""
        async def run():
            state = PipelineState()
            state.status = StageStatus.WAITING_INTERVENTION
            state.current_stage = "interrupt"

            sm = self._make_sm(state=state)
            sm.submit_intervention("abort")
            assert state.status == StageStatus.ABORTED

        asyncio.get_event_loop().run_until_complete(run())
