"""
FastAPI Pydantic Schema 定义。
"""
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class PipelineRequest(BaseModel):
    """触发流水线请求"""
    date: str = Field(..., description="分析日期，如 2026-05-29")
    config: Optional[Dict[str, Any]] = Field(default_factory=dict, description="运行配置")
    yolo_mode: bool = Field(False, description="跳过校验，快速执行")


class InterventionRequest(BaseModel):
    """人工干预请求"""
    decision: str = Field(..., description="决策: continue / abort")
    comment: Optional[str] = Field(None, description="备注")


class PipelineStatusResponse(BaseModel):
    """流水线状态响应"""
    pipeline_id: str
    current_stage: str
    status: str
    gate_results: List[Dict[str, Any]] = Field(default_factory=list)
    retry_counts: Dict[str, int] = Field(default_factory=dict)
    completed: bool = False


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str
    version: str
    sdk_version: str = "unknown"
