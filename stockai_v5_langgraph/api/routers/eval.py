"""
Eval API 路由
"""

import json
from pathlib import Path
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/v1/eval", tags=["eval"])


@router.get("/pipeline/{pipeline_id}")
async def get_eval_report(pipeline_id: str):
    """获取 Eval 评测报告"""
    report_path = Path(f"data/eval/{pipeline_id}_report.json")
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="Eval report not found")

    with open(report_path, 'r', encoding='utf-8') as f:
        return json.load(f)


@router.post("/run/{pipeline_id}")
async def run_eval(pipeline_id: str):
    """手动触发 Eval 评测"""
    # 实际项目中调用 eval 体系
    return {"pipeline_id": pipeline_id, "status": "eval_queued"}


@router.get("/benchmark")
async def get_benchmark():
    """获取历史评测基准"""
    return {
        "benchmarks": [],
        "message": "Benchmark data not yet available",
    }
