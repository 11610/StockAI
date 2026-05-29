"""PipelineState —— v5.1 核心状态定义"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Dict, List, Optional, Any
from datetime import datetime
import uuid


class StagePhase(Enum):
    """Stage 内部阶段"""
    EXECUTE = "execute"
    VALIDATE = "validate"
    AUDIT = "audit"
    TOTAL_AUDIT = "total_audit"


class StageStatus(Enum):
    """流水线整体状态"""
    RUNNING = "running"
    WAITING_INTERVENTION = "waiting_intervention"
    COMPLETED = "completed"
    ABORTED = "aborted"


class ValidationStatus(Enum):
    """校验/审核结果状态"""
    PASS = "pass"
    FAIL = "fail"
    DEGRADED = "degraded"
    USER_OVERRIDE = "user_override"


@dataclass
class GateResult:
    """单阶段校验结果"""
    status: ValidationStatus
    stage: str
    tier: str = "L1"
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checked_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class AuditResult:
    """审核结果"""
    status: ValidationStatus
    stage: str
    score: float = 0.0
    feedback: str = ""
    problem_stage: Optional[str] = None
    issues: List[str] = field(default_factory=list)


@dataclass
class PipelineState:
    """
    v5.1 Pipeline 全局状态。
    替代 v5.0 LangGraph 的 TypedDict，使用 dataclass 实现类型安全 + JSON 可序列化。
    """
    pipeline_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    date: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    config: Dict[str, Any] = field(default_factory=dict)

    # 当前执行位置
    current_stage: str = "init"
    current_phase: StagePhase = StagePhase.EXECUTE

    # 各 Stage 产物（EXECUTE 输出）
    products: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    # 校验层结果（VALIDATE 输出）
    validation_results: List[Dict[str, Any]] = field(default_factory=list)

    # Gate 校验结果（v5.1 保留字段，兼容旧代码）
    gate_results: List[Any] = field(default_factory=list)

    # 审核反馈：stage -> feedback_string，用于 _build_execution_context 注入
    audit_feedback: Dict[str, str] = field(default_factory=dict)

    # 重试计数："S1_validate" / "S1_audit" -> int
    retry_counts: Dict[str, int] = field(default_factory=dict)

    # 执行日志（用于 Eval 轨迹评估）
    execution_log: List[Dict[str, Any]] = field(default_factory=list)

    # 人工介入队列
    pending_interventions: List[Dict[str, Any]] = field(default_factory=list)

    # 流水线整体状态
    status: StageStatus = StageStatus.RUNNING

    # 已知条件（用户输入）
    known: Dict[str, Any] = field(default_factory=dict)

    # 执行指标：stage -> {phase -> 耗时_ms}
    metrics: Dict[str, Dict[str, float]] = field(default_factory=dict, repr=False)

    # 被中断时保存的 Stage，用于人工介入后精确恢复
    interrupted_stage: str = ""

    # 总审核定位的问题 Stage
    total_audit_target: Optional[str] = None

    # 以下字段兼容 agent_runtime/schemas/state.py
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    current_tier: str = "default"
    verify_records: List[Any] = field(default_factory=list)
    total_tokens: int = 0
    total_cost: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典（JSON 可持久化）"""
        d = asdict(self)
        d["current_phase"] = self.current_phase.value
        d["status"] = self.status.value

        # 递归处理 gate_results 中的枚举类型
        def _convert(obj):
            if isinstance(obj, Enum):
                return obj.value
            elif isinstance(obj, dict):
                return {k: _convert(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [_convert(v) for v in obj]
            return obj

        d = _convert(d)
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PipelineState:
        """从字典反序列化"""
        data = dict(data)
        if "current_phase" in data:
            data["current_phase"] = StagePhase(data["current_phase"])
        if "status" in data:
            data["status"] = StageStatus(data["status"])
        # 将 gate_results 从 dict 列表还原为 GateResult 对象
        if "gate_results" in data:
            data["gate_results"] = [
                GateResult(
                    status=ValidationStatus(r["status"]),
                    stage=r["stage"],
                    tier=r.get("tier", "L1"),
                    errors=r.get("errors", []),
                    warnings=r.get("warnings", []),
                    checked_at=r.get("checked_at", ""),
                )
                for r in data["gate_results"]
            ]
        known_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in known_fields}
        return cls(**filtered)

    def __repr__(self) -> str:
        return (
            f"PipelineState(id={self.pipeline_id!r}, "
            f"stage={self.current_stage!r}, "
            f"phase={self.current_phase.value!r}, "
            f"status={self.status.value!r}, "
            f"products={list(self.products.keys())}, "
            f"log_entries={len(self.execution_log)})"
        )

    def __str__(self) -> str:
        return self.__repr__()

    def log_action(self, stage: str, action: str, details: Optional[Dict] = None):
        """记录执行日志（自动限制长度防止内存膨胀）"""
        entry = {
            "stage": stage,
            "action": action,
            "phase": self.current_phase.value,
            "timestamp": datetime.now().isoformat()
        }
        if details:
            entry.update(details)
        self.execution_log.append(entry)

        max_entries = 5000
        if len(self.execution_log) > max_entries:
            self.execution_log = self.execution_log[-max_entries:]

    def get_retry_count(self, stage: str, phase: StagePhase) -> int:
        """获取指定 stage+phase 的重试次数"""
        key = f"{stage}_{phase.value}"
        return self.retry_counts.get(key, 0)

    def increment_retry(self, stage: str, phase: StagePhase):
        """增加重试计数"""
        key = f"{stage}_{phase.value}"
        self.retry_counts[key] = self.retry_counts.get(key, 0) + 1

    def reset_retries_for_stage(self, stage: str):
        """重置指定 Stage 的所有重试计数"""
        for key in list(self.retry_counts.keys()):
            if key.startswith(stage + "_"):
                self.retry_counts[key] = 0


# Stage 分类常量（架构文档定义）
STAGES_WITH_AUDIT = {"S1", "S2", "S3", "S7"}
STAGES_VALIDATE_ONLY = {"S4", "S6", "S8"}
STAGE_ORDER = ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]
