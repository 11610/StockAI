"""
Eval 路由 —— 评测管理 API。
"""
from pathlib import Path
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/v1/eval", tags=["eval"])


@router.post("/run")
async def run_eval(pipeline_id: str):
    """手动触发 Eval 评测"""
    # 实际实现应调用 eval 模块
    return {"status": "queued", "pipeline_id": pipeline_id}


@router.get("/benchmark")
async def get_benchmark():
    """获取历史评测基准"""
    return {
        "benchmarks": [],
        "message": "历史基准数据待加载"
    }
