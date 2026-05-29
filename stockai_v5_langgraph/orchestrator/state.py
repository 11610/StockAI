"""
StockAI v5 - LangGraph Pipeline State Definition
基于架构方案 v5.1 的业务逻辑，使用 LangGraph TypedDict 定义状态
"""

from typing import Dict, List, Any, Optional, TypedDict, Annotated
from enum import Enum
from datetime import datetime
from dataclasses import dataclass, field
import operator


class StageStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    WAITING_INTERVENTION = "waiting_intervention"


class ValidationStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    WARN = "warn"
    USER_OVERRIDE = "user_override"


class StagePhase(str, Enum):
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
    score: float = 0.0
    problem_stage: str = ""  # 总审核定位的问题 Stage

    def to_dict(self) -> dict:
        return {
            "status": self.status.value,
            "stage": self.stage,
            "tier": self.tier,
            "errors": self.errors,
            "warnings": self.warnings,
            "checked_at": self.checked_at,
            "feedback": self.feedback,
            "score": self.score,
            "problem_stage": self.problem_stage,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "GateResult":
        return cls(
            status=ValidationStatus(data.get("status", "fail")),
            stage=data["stage"],
            tier=data.get("tier", "default"),
            errors=data.get("errors", []),
            warnings=data.get("warnings", []),
            checked_at=data.get("checked_at", datetime.now().isoformat()),
            feedback=data.get("feedback", ""),
            score=data.get("score", 0.0),
            problem_stage=data.get("problem_stage", ""),
        )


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
    checked_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "l1_value": self.l1_value,
            "l2_value": self.l2_value,
            "l3_value": self.l3_value,
            "verify_level": self.verify_level,
            "l2_sources": self.l2_sources,
            "l3_url": self.l3_url,
            "checked_at": self.checked_at,
        }


# === 自定义 Reducer：合并列表并去重 ===
def _dedup_merge_lists(existing: List[dict], new: List[dict]) -> List[dict]:
    """合并两个列表，基于 (stage, checked_at) 去重"""
    result = list(existing) if existing else []
    seen = {(r.get("stage"), r.get("checked_at")) for r in result}
    for item in new if new else []:
        key = (item.get("stage"), item.get("checked_at"))
        if key not in seen:
            result.append(item)
            seen.add(key)
    return result


# === LangGraph TypedDict State (用于图节点间传递) ===
class PipelineState(TypedDict):
    """
    LangGraph Pipeline 全局状态。
    使用 TypedDict + Annotated 实现状态累加。
    """
    # 基础信息
    pipeline_id: str
    date: str
    created_at: str

    # 流水线进度
    current_stage: str  # "init" / "S1" / "S2" / ... / "done"
    current_phase: str  # "execute" / "validate" / "audit" / "total_audit"
    current_tier: str
    status: str

    # 产物（核心数据）
    products: Annotated[Dict[str, Any], operator.or_]
    # { "S1": {...}, "S2": {...}, "S3": {...}, ... }

    # 校验结果（累积）- 使用去重合并替代 operator.add
    gate_results: Annotated[List[dict], _dedup_merge_lists]

    # 重试计数
    retry_counts: Annotated[Dict[str, int], operator.or_]

    # 审核反馈（Stage -> feedback）
    audit_feedback: Annotated[Dict[str, str], operator.or_]

    # 总审核目标
    total_audit_target: Optional[str]

    # 三级验证状态
    verify_records: Annotated[List[dict], _dedup_merge_lists]

    # 用户介入队列
    pending_interventions: Annotated[List[dict], _dedup_merge_lists]

    # 配置
    config: Dict[str, Any]

    # 执行元数据
    execution_log: Annotated[List[dict], operator.add]
    total_tokens: int
    total_cost: float

    # 信号字段（用于条件边路由）
    next_action: str  # "continue" / "retry" / "intervene" / "advance"
    last_validation_status: str  # "pass" / "fail"
    last_audit_status: str  # "pass" / "fail"


def create_initial_state(pipeline_id: str, date: str, config: dict = None) -> PipelineState:
    """创建初始 Pipeline 状态"""
    return {
        "pipeline_id": pipeline_id,
        "date": date,
        "created_at": datetime.now().isoformat(),
        "current_stage": "init",
        "current_phase": "execute",
        "current_tier": "default",
        "status": StageStatus.PENDING.value,
        "products": {},
        "gate_results": [],
        "retry_counts": {},
        "audit_feedback": {},
        "total_audit_target": None,
        "verify_records": [],
        "pending_interventions": [],
        "config": config or {},
        "execution_log": [],
        "total_tokens": 0,
        "total_cost": 0.0,
        "next_action": "continue",
        "last_validation_status": "",
        "last_audit_status": "",
    }


# Stage 定义
STAGES_WITH_AUDIT = {"S1", "S2", "S3", "S7"}
STAGES_VALIDATE_ONLY = {"S4", "S6", "S8"}
STAGE_ORDER = ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]


def get_next_stage(current_stage: str) -> Optional[str]:
    """获取下一 Stage"""
    try:
        idx = STAGE_ORDER.index(current_stage)
        if idx + 1 < len(STAGE_ORDER):
            return STAGE_ORDER[idx + 1]
    except ValueError:
        pass
    return None
