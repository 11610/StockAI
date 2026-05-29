"""
System 路由 —— 健康检查和系统信息。
"""
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "ok",
        "version": "1.1.0",
        "sdk_version": "openai-agents>=0.1"
    }


@router.get("/ready")
async def readiness_check():
    """就绪检查"""
    return {"status": "ready"}
