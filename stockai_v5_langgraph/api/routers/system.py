"""
System API 路由
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "ok",
        "version": "5.0.0-langgraph",
        "framework": "LangGraph",
    }


@router.get("/metrics")
async def metrics():
    """Prometheus 指标（预留）"""
    return {
        "pipelines_total": 0,
        "pipelines_completed": 0,
        "pipelines_failed": 0,
        "avg_duration_ms": 0,
    }
