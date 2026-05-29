"""编排器 —— 状态机核心"""
from stockai_v5.orchestrator.state import (
    PipelineState,
    StagePhase,
    StageStatus,
    ValidationStatus,
    STAGES_WITH_AUDIT,
    STAGES_VALIDATE_ONLY,
    STAGE_ORDER,
)

# StateMachine 延迟导入以避免循环依赖
# from stockai_v5.orchestrator.state_machine import StateMachine

__all__ = [
    "PipelineState",
    "StagePhase",
    "StageStatus",
    "ValidationStatus",
    "STAGES_WITH_AUDIT",
    "STAGES_VALIDATE_ONLY",
    "STAGE_ORDER",
]
