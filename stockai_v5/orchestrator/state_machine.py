"""手写状态机 —— StockAI v5.1 核心编排引擎

替代 v5.0 的 LangGraph StateGraph，使用纯 Python 实现显式控制流。
"""
from __future__ import annotations
import asyncio
from typing import Dict, Any, Optional, Callable
from datetime import datetime

import time

from stockai_v5.orchestrator.state import (
    PipelineState, StagePhase, StageStatus, ValidationStatus,
    STAGES_WITH_AUDIT, STAGES_VALIDATE_ONLY, STAGE_ORDER
)
from stockai_v5.validation.engine import ValidationEngine, ValidationResult, AuditResult
from stockai_v5.exceptions import StageNotFoundError, MaxRetryExceededError, StageTimeoutError, PipelineTimeoutError


class StateMachine:
    """
    v5.1 手写状态机。

    核心设计：
    - 每个 Stage 通过 match phase 决定下一步动作
    - S1/S2/S3/S7 有完整 EXECUTE→VALIDATE→AUDIT 循环
    - S4/S6/S8 只有 EXECUTE→VALIDATE
    - S5 在 S7 之后作为 TOTAL_AUDIT
    - 失败时返回该 Stage 的 EXECUTE，带上审核反馈
    """

    def __init__(
        self,
        state: PipelineState,
        validation_engine: ValidationEngine,
        stage_runners: Dict[str, Callable],
        stage_auditors: Optional[Dict[str, Callable]] = None,
        total_auditor: Optional[Callable] = None,
        max_retries: int | None = None
    ):
        from stockai_v5.config import get_config
        self.state = state
        self.validation_engine = validation_engine
        self.stage_runners = stage_runners
        self.stage_auditors = stage_auditors or {}
        self.total_auditor = total_auditor
        self.max_retries = max_retries if max_retries is not None else get_config().pipeline.max_retries
        self._intervention_event: Optional[asyncio.Event] = None

    # ==== 主入口 ====
    async def run(self) -> PipelineState:
        """运行状态机直到完成或需要人工介入（支持总超时，0 表示不限制）"""
        from stockai_v5.config import get_config
        pipeline_timeout = get_config().pipeline.pipeline_timeout_seconds
        if pipeline_timeout > 0:
            try:
                await asyncio.wait_for(self._run_loop(), timeout=pipeline_timeout)
            except asyncio.TimeoutError:
                self.state.status = StageStatus.ABORTED
                self.state.log_action("pipeline", "timeout", {"timeout_seconds": pipeline_timeout})
                raise PipelineTimeoutError(
                    f"流水线整体执行超过 {pipeline_timeout} 秒",
                    timeout_seconds=pipeline_timeout
                )
        else:
            await self._run_loop()
        return self.state

    async def _run_loop(self):
        """状态机主循环"""
        while self.state.status == StageStatus.RUNNING:
            stage = self.state.current_stage
            phase = self.state.current_phase

            if stage == "done":
                self.state.status = StageStatus.COMPLETED
                break

            if stage == "interrupt":
                await self._wait_for_intervention()
                continue

            # 根据 phase 路由
            if phase == StagePhase.EXECUTE:
                await self._phase_execute(stage)
            elif phase == StagePhase.VALIDATE:
                await self._phase_validate(stage)
            elif phase == StagePhase.AUDIT:
                await self._phase_audit(stage)
            elif phase == StagePhase.TOTAL_AUDIT:
                await self._phase_total_audit()
            else:
                raise ValueError(f"未知 phase: {phase}")

    # ==== 各 Phase 处理 ====
    async def _phase_execute(self, stage: str):
        """EXECUTE 阶段：调用 Stage Agent 生成产物"""
        self.state.log_action(stage, "execute_start")
        start = time.perf_counter()

        runner = self.stage_runners.get(stage)
        if not runner:
            raise StageNotFoundError(f"Stage {stage} 没有注册 runner")

        # 构建执行上下文（注入审核反馈）
        context = self._build_execution_context(stage)

        # 执行 Agent（单阶段超时，0 表示不限制）
        from stockai_v5.config import get_config
        stage_timeout = get_config().pipeline.stage_timeout_seconds
        if stage_timeout > 0:
            try:
                product = await asyncio.wait_for(runner(context), timeout=stage_timeout)
            except asyncio.TimeoutError:
                self.state.log_action(stage, "execute_timeout", {"timeout_seconds": stage_timeout})
                raise StageTimeoutError(
                    f"Stage {stage} 执行超过 {stage_timeout} 秒",
                    stage=stage,
                    timeout_seconds=stage_timeout
                )
        else:
            product = await runner(context)
        self.state.products[stage] = product

        elapsed = (time.perf_counter() - start) * 1000
        self._record_metric(stage, "execute", elapsed)
        self.state.log_action(stage, "execute_done", {"product_keys": list(product.keys()), "duration_ms": round(elapsed, 2)})

        # 推进到 VALIDATE
        self.state.current_phase = StagePhase.VALIDATE

    async def _phase_validate(self, stage: str):
        """VALIDATE 阶段：规则校验"""
        self.state.log_action(stage, "validate_start")
        start = time.perf_counter()

        product = self.state.products.get(stage, {})
        result = self.validation_engine.validate(stage, product)

        elapsed = (time.perf_counter() - start) * 1000
        self._record_metric(stage, "validate", elapsed)

        self.state.validation_results.append({
            "stage": stage,
            "status": result.status.value,
            "errors": result.errors,
            "timestamp": datetime.now().isoformat()
        })

        if result.status == ValidationStatus.PASS:
            self.state.log_action(stage, "validate_pass", {"duration_ms": round(elapsed, 2)})

            # 有审核循环的 Stage 推进到 AUDIT
            if stage in STAGES_WITH_AUDIT:
                self.state.current_phase = StagePhase.AUDIT
            else:
                # 无审核的 Stage 直接推进到下一 Stage
                self._advance_to_next_stage(stage)
        else:
            self.state.log_action(stage, "validate_fail", {"errors": result.errors, "duration_ms": round(elapsed, 2)})
            await self._handle_failure(stage, "validate", result)

    async def _phase_audit(self, stage: str):
        """AUDIT 阶段：逻辑审核（仅 S1/S2/S3/S7）"""
        self.state.log_action(stage, "audit_start")
        start = time.perf_counter()

        auditor = self.stage_auditors.get(stage)
        if not auditor:
            raise StageNotFoundError(f"Stage {stage} 没有注册 auditor")

        product = self.state.products.get(stage, {})
        upstream = self._build_upstream_summary(stage)

        result: AuditResult = await auditor(product=product, stage=stage, upstream=upstream)

        elapsed = (time.perf_counter() - start) * 1000
        self._record_metric(stage, "audit", elapsed)

        if result.status == ValidationStatus.PASS:
            self.state.log_action(stage, "audit_pass", {"duration_ms": round(elapsed, 2)})
            # 清理审核反馈（该 Stage 已通过）
            if stage in self.state.audit_feedback:
                del self.state.audit_feedback[stage]
            # 推进到下一 Stage
            self._advance_to_next_stage(stage)
        else:
            self.state.log_action(stage, "audit_fail", {"feedback": result.feedback, "duration_ms": round(elapsed, 2)})
            # 记录审核反馈，供下一轮 EXECUTE 注入
            self.state.audit_feedback[stage] = result.feedback
            await self._handle_failure(stage, "audit", result)

    async def _phase_total_audit(self):
        """TOTAL_AUDIT 阶段：S5 跨阶段一致性审核"""
        self.state.log_action("S5", "total_audit_start")
        start = time.perf_counter()

        if not self.total_auditor:
            raise StageNotFoundError("S5 TotalAuditor 未注册")

        products = {
            "S1": self.state.products.get("S1"),
            "S2": self.state.products.get("S2"),
            "S3": self.state.products.get("S3"),
            "S7": self.state.products.get("S7"),
        }

        result: AuditResult = await self.total_auditor(products=products)
        elapsed = (time.perf_counter() - start) * 1000
        self._record_metric("S5", "total_audit", elapsed)

        if result.status == ValidationStatus.PASS:
            self.state.log_action("S5", "total_audit_pass", {"duration_ms": round(elapsed, 2)})
            # 记录 S5 审核通过产物，供下游 S8 使用
            self.state.products["S5"] = {"audit_passed": True}
            self._advance_to_next_stage("S5")
        else:
            self.state.log_action("S5", "total_audit_fail", {
                "problem_stage": result.problem_stage,
                "feedback": result.feedback,
                "duration_ms": round(elapsed, 2)
            })
            # 定位问题 Stage，返回重试
            if result.problem_stage and result.problem_stage in STAGE_ORDER:
                self.state.current_stage = result.problem_stage
                self.state.current_phase = StagePhase.EXECUTE
                self.state.audit_feedback[result.problem_stage] = result.feedback
                # 重试计数：使用 S5 独立命名空间，避免与 Stage 自身 audit 计数冲突
                retry_key = f"S5_{result.problem_stage}_total_audit"
                retry_count = self.state.retry_counts.get(retry_key, 0)

                if retry_count < self.max_retries:
                    self.state.retry_counts[retry_key] = retry_count + 1
                    self.state.log_action("S5", "retry", {
                        "failure_type": "total_audit",
                        "retry_count": retry_count + 1,
                        "target_stage": result.problem_stage,
                        "reason": result.feedback
                    })
                else:
                    self.state.status = StageStatus.WAITING_INTERVENTION
                    self.state.interrupted_stage = result.problem_stage or "S5"
                    self.state.current_stage = "interrupt"
                    self.state.log_action("S5", "max_retry_exceeded", {
                        "failure_type": "total_audit",
                        "target_stage": result.problem_stage
                    })
            else:
                # 无法定位问题 Stage，进入人工介入
                self.state.status = StageStatus.WAITING_INTERVENTION
                self.state.interrupted_stage = "S5"
                self.state.current_stage = "interrupt"

    def _record_metric(self, stage: str, phase: str, elapsed_ms: float):
        """记录阶段执行耗时指标"""
        if stage not in self.state.metrics:
            self.state.metrics[stage] = {}
        # 累加同一 stage+phase 的耗时（重试时会累加）
        self.state.metrics[stage][phase] = self.state.metrics[stage].get(phase, 0) + elapsed_ms

    # ==== 辅助方法 ====
    def _build_execution_context(self, stage: str) -> Dict[str, Any]:
        """构建带审核反馈的执行上下文"""
        context = {
            "stage": stage,
            "date": self.state.date,
            "known": self.state.known,
        }

        # 注入上游产物
        upstream = self._build_upstream_summary(stage)
        if upstream:
            context["upstream"] = upstream

        # 注入审核反馈
        feedback = self.state.audit_feedback.get(stage)
        if feedback:
            context["audit_feedback"] = feedback

        return context

    def _build_upstream_summary(self, stage: str) -> Dict[str, Any]:
        """为当前 Stage 构建上游产物摘要"""
        summary = {}

        # S2/S3: 需要 S1
        if stage in ["S2", "S3"] and "S1" in self.state.products:
            summary["S1"] = {
                "direction": self.state.products["S1"].get("direction", "neutral"),
                "macro_score": self.state.products["S1"].get("macro_score"),
                "position_coeff": self.state.products["S1"].get("position_coeff"),
            }

        # S3: 还需要 S2
        if stage == "S3" and "S2" in self.state.products:
            summary["S2"] = {
                "top_sectors": self.state.products["S2"].get("top_sectors", []),
                "sector_scores": self.state.products["S2"].get("sector_scores", {}),
            }

        # S4: 需要 S1/S3
        if stage == "S4":
            if "S1" in self.state.products:
                summary["S1"] = {"direction": self.state.products["S1"].get("direction")}
            if "S3" in self.state.products:
                summary["S3"] = {
                    "selected_stocks": [
                        {"code": s.get("code"), "sector": s.get("sector")}
                        for s in self.state.products["S3"].get("stocks", [])
                    ]
                }

        # S6: 需要 S1-S4（S5 在 S7 之后，所以 S6 看不到 S5）
        if stage == "S6":
            for s in ["S1", "S2", "S3", "S4"]:
                if s in self.state.products:
                    # Fresh Context 反向审计需要看到上游实际内容
                    summary[s] = self.state.products[s]

        # S7: 需要 S1-S6
        if stage == "S7":
            if "S1" in self.state.products:
                summary["S1"] = {"direction": self.state.products["S1"].get("direction")}
            if "S4" in self.state.products:
                summary["S4"] = {"calc_passed": self.state.products["S4"].get("calc_passed", False)}

        # S5 TotalAudit: 需要 S1/S2/S3/S7
        if stage == "S5":
            for s in ["S1", "S2", "S3", "S7"]:
                if s in self.state.products:
                    summary[s] = self.state.products[s]

        # S8: 需要 S5/S7
        if stage == "S8":
            if "S5" in self.state.products:
                summary["S5"] = {
                    "audit_passed": self.state.products["S5"].get("audit_passed", False),
                }
            if "S7" in self.state.products:
                summary["S7"] = {"backtest_passed": self.state.products["S7"].get("backtest_passed", False)}

        return summary

    async def _handle_failure(self, stage: str, failure_type: str, result):
        """统一处理失败：重试或人工介入"""
        retry_key = f"{stage}_{failure_type}"
        retry_count = self.state.retry_counts.get(retry_key, 0)

        if retry_count < self.max_retries:
            # 重试：回到 EXECUTE
            self.state.retry_counts[retry_key] = retry_count + 1
            self.state.current_phase = StagePhase.EXECUTE
            self.state.log_action(stage, "retry", {
                "failure_type": failure_type,
                "retry_count": retry_count + 1,
                "reason": result.errors if isinstance(result, ValidationResult) else result.feedback
            })
        else:
            # 重试耗尽，进入人工介入
            self.state.status = StageStatus.WAITING_INTERVENTION
            self.state.interrupted_stage = stage
            self.state.current_stage = "interrupt"
            self.state.log_action(stage, "max_retry_exceeded", {"failure_type": failure_type})

    def _advance_to_next_stage(self, current_stage: str):
        """推进到下一 Stage"""
        try:
            idx = STAGE_ORDER.index(current_stage)
            if idx + 1 < len(STAGE_ORDER):
                next_stage = STAGE_ORDER[idx + 1]
                self.state.current_stage = next_stage
                # 确定新 Stage 的初始 phase
                if next_stage == "S5":
                    self.state.current_phase = StagePhase.TOTAL_AUDIT
                elif next_stage in STAGES_WITH_AUDIT:
                    self.state.current_phase = StagePhase.EXECUTE
                elif next_stage in STAGES_VALIDATE_ONLY:
                    self.state.current_phase = StagePhase.EXECUTE
                else:
                    self.state.current_phase = StagePhase.EXECUTE
                # 重置新 Stage 的重试计数
                self.state.reset_retries_for_stage(next_stage)
                return
        except ValueError:
            pass

        self.state.current_stage = "done"

    # ==== 人工介入 ====
    async def _wait_for_intervention(self):
        """等待人工介入决策"""
        self._intervention_event = asyncio.Event()
        await self._intervention_event.wait()

    def submit_intervention(self, decision: str):
        """提交人工介入决策：'continue' 或 'abort'"""
        self.state.pending_interventions.append({
            "stage": self.state.current_stage,
            "decision": decision,
            "timestamp": datetime.now().isoformat()
        })

        if decision == "abort":
            self.state.status = StageStatus.ABORTED
        else:
            # 继续：从被中断的 Stage 恢复（使用精确保存的字段）
            self.state.status = StageStatus.RUNNING
            target = self.state.interrupted_stage
            if target and target in STAGE_ORDER:
                self.state.current_stage = target
            else:
                self.state.current_stage = "S1"
            self.state.current_phase = StagePhase.EXECUTE

        if self._intervention_event:
            self._intervention_event.set()
