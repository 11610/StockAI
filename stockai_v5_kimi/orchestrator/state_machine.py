"""
StateMachine —— StockAI 核心状态机（v5.1）。
手写状态机，支持 Stage 内执行→校验→审核循环 + 总审核。
"""
import asyncio
from datetime import datetime
from typing import Dict, Any, Set, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum

from stockai_v5_kimi.agent_runtime.checkpoint import CheckpointManager
from stockai_v5_kimi.orchestrator.state import PipelineState, StageStatus, ValidationStatus, StagePhase, GateResult, AuditResult
from stockai_v5_kimi.validation.engine import ValidationEngine


# 需要完整循环（执行→校验→审核）的 Stage
STAGES_WITH_AUDIT: Set[str] = {"S1", "S2", "S3", "S7"}

# 只需要校验（执行→校验）的 Stage
STAGES_VALIDATE_ONLY: Set[str] = {"S4", "S6", "S8"}

# Stage 执行顺序
STAGE_ORDER = ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]


@dataclass
class StateMachine:
    """
    StockAI 核心状态机（v5.1 修订版）。
    支持 Stage 内执行→校验→审核循环 + 总审核。
    """
    state: PipelineState
    checkpoint_mgr: CheckpointManager
    validation_engine: ValidationEngine
    agents: Dict[str, Any]  # Stage 执行 Agent 映射
    stage_auditor: Optional[Any] = None   # 阶段审核器
    total_auditor: Optional[Any] = None   # 总审核器
    max_retries: int = 3

    def __post_init__(self):
        # Stage 处理函数映射
        self.stage_handlers: Dict[str, Callable] = {}
        self._intervention_event: Optional[asyncio.Event] = None

    def register_handler(self, stage: str, handler: Callable):
        """注册 Stage 处理函数"""
        self.stage_handlers[stage] = handler

    async def run(self) -> PipelineState:
        """状态机主循环"""
        self.state.status = StageStatus.RUNNING

        while self.state.current_stage not in ("done", "interrupt"):
            # 保存 checkpoint（每个状态转换前）
            self.checkpoint_mgr.save(self.state)

            stage = self.state.current_stage
            phase = self.state.current_phase

            # ==== 初始化 ====
            if stage == "init":
                self.state.current_stage = "S1"
                self.state.current_phase = StagePhase.EXECUTE
                self._log_action("init", "advance", {"to": "S1"})
                continue

            # ==== 执行阶段 ====
            if phase == StagePhase.EXECUTE:
                if stage == "S5":
                    # S5 是总审核，无 EXECUTE 阶段，直接进入 TOTAL_AUDIT
                    self.state.current_phase = StagePhase.TOTAL_AUDIT
                else:
                    await self._execute_stage(stage)
                    self.state.current_phase = StagePhase.VALIDATE
                continue

            # ==== 校验阶段 ====
            if phase == StagePhase.VALIDATE:
                validation = await self._run_validation(stage)

                if validation.status == ValidationStatus.PASS:
                    # 校验通过
                    if stage in STAGES_WITH_AUDIT:
                        # 需要审核的 Stage → 进入审核
                        self.state.current_phase = StagePhase.AUDIT
                    else:
                        # 不需要审核的 Stage → 直接进入下一 Stage
                        self._advance_to_next_stage(stage)
                else:
                    # 校验失败 → 处理失败（重试或中断）
                    should_continue = await self._handle_failure(stage, "validate", validation)
                    if not should_continue:
                        break
                continue

            # ==== 审核阶段（S1/S2/S3/S7）====
            if phase == StagePhase.AUDIT:
                audit_result = await self._run_stage_audit(stage)

                if audit_result.status == ValidationStatus.PASS:
                    # 阶段审核通过 → 进入下一 Stage
                    self._advance_to_next_stage(stage)
                else:
                    # 审核失败 → 处理失败（重试或中断）
                    self.state.audit_feedback[stage] = audit_result.feedback
                    should_continue = await self._handle_failure(stage, "audit", audit_result)
                    if not should_continue:
                        break
                continue

            # ==== 总审核阶段（S5）====
            if phase == StagePhase.TOTAL_AUDIT:
                total_audit = await self._run_total_audit()

                if total_audit.status == ValidationStatus.PASS:
                    # 总审核通过 → 进入 S4 计算
                    self._advance_to_next_stage("S5")
                else:
                    # 总审核失败 → 定位问题 Stage，返回重新执行
                    problem_stage = total_audit.problem_stage or "S1"
                    self.state.total_audit_target = problem_stage
                    self.state.audit_feedback[problem_stage] = total_audit.feedback
                    # 重置问题 Stage 的重试计数（给它新的机会）
                    for key in list(self.state.retry_counts.keys()):
                        if key.startswith(problem_stage):
                            self.state.retry_counts[key] = 0
                    self.state.current_stage = problem_stage
                    self.state.current_phase = StagePhase.EXECUTE
                    self._log_action("S5", "total_audit_fail", {
                        "problem_stage": problem_stage,
                        "feedback": total_audit.feedback
                    })
                continue

            # ==== 人工介入 ====
            if stage == "interrupt":
                await self._wait_for_intervention()
                if self.state.status == StageStatus.ABORTED:
                    self.state.current_stage = "done"
                else:
                    resume_stage = self.state.pending_interventions[-1].get("stage", "S1")
                    self.state.current_stage = resume_stage
                    self.state.current_phase = StagePhase.EXECUTE
                continue

        # 最终保存
        if self.state.status != StageStatus.ABORTED:
            self.state.status = StageStatus.COMPLETED
        self.checkpoint_mgr.save(self.state)
        return self.state

    async def _execute_stage(self, stage: str):
        """执行单个 Stage"""
        handler = self.stage_handlers.get(stage)
        if not handler:
            raise ValueError(f"未注册 Stage 处理函数: {stage}")

        context = self._build_execution_context(stage)
        self._log_action(stage, "execute_start", {
            "has_feedback": stage in self.state.audit_feedback
        })

        result = await handler(context)
        self.state.products[stage] = result
        self._log_action(stage, "execute_complete")

    def _build_execution_context(self, stage: str) -> dict:
        """
        构建 Stage 执行上下文。
        自动注入审核反馈（如果有）。
        """
        context = {"state": self.state, "date": self.state.date}

        # 注入总审核反馈（必须先于普通反馈的删除，否则会被误删）
        if self.state.total_audit_target == stage and stage in self.state.audit_feedback:
            context["total_audit_feedback"] = self.state.audit_feedback[stage]
            self.state.total_audit_target = None

        # 注入审核反馈
        if stage in self.state.audit_feedback:
            context["audit_feedback"] = self.state.audit_feedback[stage]
            del self.state.audit_feedback[stage]

        return context

    async def _run_validation(self, stage: str) -> GateResult:
        """运行产物校验（规则层）"""
        product = self.state.products.get(stage)
        result = await self.validation_engine.check(
            product=product,
            stage=stage,
            state=self.state
        )
        self.state.gate_results.append(result)
        self._log_action(stage, "validate", {"status": result.status.value, "tier": result.tier})
        return result

    async def _run_stage_audit(self, stage: str) -> AuditResult:
        """运行阶段审核（逻辑/质量层）"""
        if not self.stage_auditor:
            # 无审核器时默认通过，但仍记录 audit 日志
            result = AuditResult(status=ValidationStatus.PASS, stage=stage, score=100)
            self._log_action(stage, "audit", {
                "status": result.status.value,
                "feedback": result.feedback
            })
            return result

        product = self.state.products.get(stage)
        result = await self.stage_auditor.audit(
            product=product,
            stage=stage,
            upstream=self._build_upstream_summary(stage)
        )
        self._log_action(stage, "audit", {
            "status": result.status.value,
            "feedback": result.feedback
        })
        return result

    async def _run_total_audit(self) -> AuditResult:
        """运行总审核（S5）"""
        if not self.total_auditor:
            result = AuditResult(status=ValidationStatus.PASS, stage="S5", score=100)
            self._log_action("S5", "total_audit", {
                "status": result.status.value,
                "problem_stage": result.problem_stage
            })
            return result

        products = {
            "S1": self.state.products.get("S1"),
            "S2": self.state.products.get("S2"),
            "S3": self.state.products.get("S3"),
            "S7": self.state.products.get("S7"),
        }
        result = await self.total_auditor.audit(products)
        self._log_action("S5", "total_audit", {
            "status": result.status.value,
            "problem_stage": result.problem_stage
        })
        return result

    async def _handle_failure(self, stage: str, failure_type: str, result) -> bool:
        """
        统一处理失败。
        返回 True 表示继续（重试），False 表示中断。
        """
        retry_key = f"{stage}_{failure_type}"
        retry_count = self.state.retry_counts.get(retry_key, 0)

        if retry_count < self.max_retries:
            self.state.retry_counts[retry_key] = retry_count + 1
            self.state.current_phase = StagePhase.EXECUTE
            errors = getattr(result, "errors", [])
            feedback = getattr(result, "feedback", "")
            self._log_action(stage, "retry", {
                "failure_type": failure_type,
                "retry_count": retry_count + 1,
                "reason": errors or feedback
            })
            return True
        else:
            self.state.status = StageStatus.WAITING_INTERVENTION
            self.state.current_stage = "interrupt"
            self._log_action(stage, "max_retry_exceeded", {"failure_type": failure_type})
            return False

    def _advance_to_next_stage(self, current_stage: str):
        """推进到下一 Stage"""
        try:
            idx = STAGE_ORDER.index(current_stage)
            if idx + 1 < len(STAGE_ORDER):
                next_stage = STAGE_ORDER[idx + 1]
                self.state.current_stage = next_stage
                self.state.current_phase = StagePhase.EXECUTE
                # 重置新 Stage 的重试计数
                for key in list(self.state.retry_counts.keys()):
                    if key.startswith(next_stage):
                        self.state.retry_counts[key] = 0
                self._log_action(current_stage, "advance", {"to": next_stage})
                return
        except ValueError:
            pass
        self.state.current_stage = "done"
        self._log_action(current_stage, "advance", {"to": "done"})

    def _build_upstream_summary(self, stage: str) -> dict:
        """构建上游产物摘要"""
        summary = {}
        if stage in ["S2", "S3", "S7"] and "S1" in self.state.products:
            summary["S1"] = {
                "position_coeff": self.state.products["S1"].get("position_coeff"),
                "direction": self.state.products["S1"].get("direction", "neutral")
            }
        if stage == "S3" and "S2" in self.state.products:
            summary["S2"] = {
                "top_sectors": self.state.products["S2"].get("top_sectors", [])
            }
        return summary

    def _log_action(self, stage: str, action: str, details: dict = None):
        """记录执行日志"""
        log_entry = {
            "stage": stage,
            "action": action,
            "timestamp": datetime.now().isoformat()
        }
        if details:
            log_entry.update(details)
        self.state.execution_log.append(log_entry)

    # ==== 人工介入 ====
    async def _wait_for_intervention(self):
        self._intervention_event = asyncio.Event()
        await self._intervention_event.wait()

    def submit_intervention(self, decision: str):
        """提交人工干预决策"""
        self.state.pending_interventions.append({
            "stage": self.state.current_stage,
            "decision": decision,
            "timestamp": datetime.now().isoformat()
        })

        if decision == "abort":
            self.state.status = StageStatus.ABORTED
        else:
            self.state.status = StageStatus.RUNNING
            interrupted_stage = self.state.pending_interventions[-1].get("stage", "S1")
            self.state.current_stage = interrupted_stage
            self.state.current_phase = StagePhase.EXECUTE
            for key in list(self.state.retry_counts.keys()):
                if key.startswith(interrupted_stage):
                    self.state.retry_counts[key] = 0

        if self._intervention_event:
            self._intervention_event.set()
