"""
FastAPI 依赖注入
"""

from functools import lru_cache

from validation.engine import ValidationEngine, StageAuditor, TotalAuditor
from agent_runtime.checkpoint import CheckpointManager


@lru_cache()
def get_checkpoint_manager() -> CheckpointManager:
    return CheckpointManager()


@lru_cache()
def get_validation_engine() -> ValidationEngine:
    return ValidationEngine()


@lru_cache()
def get_stage_auditor() -> StageAuditor:
    return StageAuditor()


@lru_cache()
def get_total_auditor() -> TotalAuditor:
    return TotalAuditor()
