"""
FastAPI 依赖注入。
"""
from typing import Dict, Any

from stockai_v5_kimi.agent_runtime.checkpoint import CheckpointManager
from stockai_v5_kimi.validation.engine import ValidationEngine


# 全局组件实例（生产环境应使用依赖注入框架）
_checkpoint_mgr: CheckpointManager = None
_validation_engine: ValidationEngine = None


def get_checkpoint_mgr() -> CheckpointManager:
    global _checkpoint_mgr
    if _checkpoint_mgr is None:
        _checkpoint_mgr = CheckpointManager()
    return _checkpoint_mgr


def get_validation_engine() -> ValidationEngine:
    global _validation_engine
    if _validation_engine is None:
        _validation_engine = ValidationEngine()
    return _validation_engine
