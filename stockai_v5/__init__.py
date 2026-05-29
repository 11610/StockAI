"""StockAI v5.1 — Agent 驱动的股票分析流水线

核心模块：
- orchestrator: 状态机编排引擎
- validation: 外部校验与审核层
- agent_runtime: Agent 运行时与 checkpoint
- api: FastAPI HTTP 服务
- eval: 执行轨迹评估
"""
from stockai_v5.config import get_config, set_config, AppConfig
from stockai_v5.exceptions import StockAIError, PipelineError, ValidationError

__version__ = "5.1.0"

__all__ = [
    "get_config",
    "set_config",
    "AppConfig",
    "StockAIError",
    "PipelineError",
    "ValidationError",
]
