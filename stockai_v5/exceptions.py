"""StockAI v5.1 自定义异常体系

语义化异常替代通用的 RuntimeError/ValueError，便于调用方精准捕获和处理。
"""
from __future__ import annotations


class StockAIError(Exception):
    """所有 StockAI 异常的基类"""
    pass


class PipelineError(StockAIError):
    """流水线执行过程中的通用错误"""
    pass


class StageNotFoundError(PipelineError):
    """Stage 未注册 runner 或 auditor"""
    pass


class ValidationError(PipelineError):
    """校验层发现产物不符合规则"""
    def __init__(self, message: str, stage: str | None = None, errors: list | None = None):
        super().__init__(message)
        self.stage = stage
        self.errors = errors or []


class AuditError(PipelineError):
    """审核层发现逻辑不一致"""
    def __init__(self, message: str, stage: str | None = None, feedback: str = ""):
        super().__init__(message)
        self.stage = stage
        self.feedback = feedback


class MaxRetryExceededError(PipelineError):
    """Stage 重试次数达到上限，需要人工介入"""
    def __init__(self, message: str, stage: str = "", failure_type: str = ""):
        super().__init__(message)
        self.stage = stage
        self.failure_type = failure_type


class CheckpointError(StockAIError):
    """Checkpoint 保存/加载失败"""
    pass


class AgentError(StockAIError):
    """Agent SDK 调用失败"""
    pass


class ConfigError(StockAIError):
    """配置错误"""
    pass


class StageTimeoutError(PipelineError):
    """Stage 执行超时"""
    def __init__(self, message: str, stage: str = "", timeout_seconds: float = 0.0):
        super().__init__(message)
        self.stage = stage
        self.timeout_seconds = timeout_seconds


class PipelineTimeoutError(PipelineError):
    """整个流水线执行超时"""
    def __init__(self, message: str, timeout_seconds: float = 0.0):
        super().__init__(message)
        self.timeout_seconds = timeout_seconds
