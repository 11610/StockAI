"""StockAI v5.1 自定义异常"""


class StockAIError(Exception):
    """基础异常"""
    pass


class AgentError(StockAIError):
    """Agent 调用异常"""
    pass


class StageNotFoundError(StockAIError):
    """Stage 未找到"""
    pass


class MaxRetryExceededError(StockAIError):
    """重试次数耗尽"""
    def __init__(self, message: str, stage: str, phase: str):
        super().__init__(message)
        self.stage = stage
        self.phase = phase


class StageTimeoutError(StockAIError):
    """Stage 执行超时"""
    def __init__(self, message: str, stage: str, timeout_seconds: float):
        super().__init__(message)
        self.stage = stage
        self.timeout_seconds = timeout_seconds


class PipelineTimeoutError(StockAIError):
    """流水线整体超时"""
    def __init__(self, message: str, timeout_seconds: float):
        super().__init__(message)
        self.timeout_seconds = timeout_seconds


class ValidationError(StockAIError):
    """产物校验失败"""
    pass


class CheckpointError(StockAIError):
    """Checkpoint 操作失败"""
    pass
