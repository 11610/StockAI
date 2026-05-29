"""
PipelineState 定义 —— v5.1 核心状态模型。
使用标准 dataclass，无框架依赖，JSON 可序列化。
"""
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
from datetime import datetime
from enum import Enum


class StageStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    WAITING_INTERVENTION = "waiting_intervention"
    ABORTED = "aborted"


class ValidationStatus(Enum):
    PASS = "pass"
    FAIL = "fail"
    WARN = "warn"
    USER_OVERRIDE = "user_override"


class StagePhase(Enum):
    """Stage 内子阶段"""
    EXECUTE = "execute"
    VALIDATE = "validate"
    AUDIT = "audit"
    TOTAL_AUDIT = "total_audit"


@dataclass
class GateResult:
    """单阶段校验结果"""
    status: ValidationStatus
    stage: str
    tier: str
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checked_at: str = field(default_factory=lambda: datetime.now().isoformat())
    feedback: str = ""  # 审核反馈，用于下一轮修正
    score: int = 0


@dataclass
class VerifyRecord:
    """单字段三级验证记录"""
    field: str
    l1_value: Any = None
    l2_value: Any = None
    l3_value: Any = None
    verify_level: str = "L1"  # "L1" / "L2" / "L3"
    l2_sources: List[str] = field(default_factory=list)
    l3_url: str = ""


@dataclass
class AuditResult:
    """审核结果"""
    status: ValidationStatus
    stage: str = ""
    score: int = 0
    feedback: str = ""
    issues: List[str] = field(default_factory=list)
    problem_stage: Optional[str] = None  # 总审核定位的问题 Stage


@dataclass
class PipelineState:
    """
    v5.1 全局状态。
    纯 Python dataclass，无框架依赖，JSON 可序列化。
    """
    # 基础信息
    pipeline_id: str
    date: str
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    # 流水线进度
    current_stage: str = "init"    # "init" / "S1" / "S2" / ... / "done"
    current_phase: StagePhase = StagePhase.EXECUTE
    current_tier: str = "default"
    status: StageStatus = StageStatus.PENDING

    # 产物
    products: Dict[str, Any] = field(default_factory=dict)

    # 校验结果（累积）
    gate_results: List[GateResult] = field(default_factory=list)

    # 重试计数（按 stage_phase，如 "S1_validate"、"S1_audit"）
    retry_counts: Dict[str, int] = field(default_factory=dict)

    # 审核反馈
    audit_feedback: Dict[str, str] = field(default_factory=dict)

    # 总审核目标
    total_audit_target: Optional[str] = None

    # 三级验证状态
    verify_records: List[VerifyRecord] = field(default_factory=list)

    # 用户介入队列
    pending_interventions: List[Dict[str, Any]] = field(default_factory=list)

    # 配置（模型选择、温度等）
    config: Dict[str, Any] = field(default_factory=dict)

    # 执行元数据
    execution_log: List[Dict[str, Any]] = field(default_factory=list)
    total_tokens: int = 0
    total_cost: float = 0.0

    def to_dict(self) -> dict:
        """序列化为字典，用于 checkpoint 保存"""
        return {
            "pipeline_id": self.pipeline_id,
            "date": self.date,
            "created_at": self.created_at,
            "current_stage": self.current_stage,
            "current_phase": self.current_phase.value,
            "current_tier": self.current_tier,
            "status": self.status.value,
            "audit_feedback": self.audit_feedback,
            "total_audit_target": self.total_audit_target,
            "products": self.products,
            "gate_results": [
                {
                    "status": r.status.value,
                    "stage": r.stage,
                    "tier": r.tier,
                    "errors": r.errors,
                    "warnings": r.warnings,
                    "checked_at": r.checked_at,
                    "feedback": r.feedback,
                    "score": r.score
                }
                for r in self.gate_results
            ],
            "retry_counts": self.retry_counts,
            "verify_records": [
                {
                    "field": r.field,
                    "l1_value": r.l1_value,
                    "l2_value": r.l2_value,
                    "l3_value": r.l3_value,
                    "verify_level": r.verify_level,
                    "l2_sources": r.l2_sources,
                    "l3_url": r.l3_url
                }
                for r in self.verify_records
            ],
            "pending_interventions": self.pending_interventions,
            "config": self.config,
            "execution_log": self.execution_log,
            "total_tokens": self.total_tokens,
            "total_cost": self.total_cost
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PipelineState":
        """从字典反序列化，用于 checkpoint 恢复"""
        state = cls(
            pipeline_id=data["pipeline_id"],
            date=data["date"],
            created_at=data.get("created_at", datetime.now().isoformat()),
            current_stage=data.get("current_stage", "init"),
            current_phase=StagePhase(data.get("current_phase", "execute")),
            current_tier=data.get("current_tier", "default"),
            status=StageStatus(data.get("status", "pending")),
            audit_feedback=data.get("audit_feedback", {}),
            total_audit_target=data.get("total_audit_target"),
            products=data.get("products", {}),
            gate_results=[
                GateResult(
                    status=ValidationStatus(r["status"]),
                    stage=r["stage"],
                    tier=r["tier"],
                    errors=r.get("errors", []),
                    warnings=r.get("warnings", []),
                    checked_at=r.get("checked_at", ""),
                    feedback=r.get("feedback", ""),
                    score=r.get("score", 0)
                )
                for r in data.get("gate_results", [])
            ],
            retry_counts=data.get("retry_counts", {}),
            verify_records=[
                VerifyRecord(
                    field=r["field"],
                    l1_value=r.get("l1_value"),
                    l2_value=r.get("l2_value"),
                    l3_value=r.get("l3_value"),
                    verify_level=r.get("verify_level", "L1"),
                    l2_sources=r.get("l2_sources", []),
                    l3_url=r.get("l3_url", "")
                )
                for r in data.get("verify_records", [])
            ],
            pending_interventions=data.get("pending_interventions", []),
            config=data.get("config", {}),
            execution_log=data.get("execution_log", []),
            total_tokens=data.get("total_tokens", 0),
            total_cost=data.get("total_cost", 0.0)
        )
        return state
