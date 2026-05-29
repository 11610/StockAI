"""
Pipeline 路由 —— 流水线管理 API。
"""
import uuid
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from stockai_v5_sdk.agent_runtime.schemas.state import PipelineState, StageStatus
from stockai_v5_sdk.agent_runtime.checkpoint import CheckpointManager
from stockai_v5_sdk.validation.engine import ValidationEngine
from stockai_v5_sdk.orchestrator.state_machine import StateMachine
from stockai_v5_sdk.orchestrator.handlers.stage_runner import StageRunner
from stockai_v5_sdk.api.schemas import PipelineRequest, InterventionRequest

router = APIRouter(prefix="/api/v1/pipeline", tags=["pipeline"])

# 内存中的任务状态与状态机实例
job_store: Dict[str, Dict[str, Any]] = {}
active_state_machines: Dict[str, StateMachine] = {}

# 全局组件
checkpoint_mgr = CheckpointManager()
validation_engine = ValidationEngine()


def _create_mock_agents():
    """创建 Mock Agent（实际环境应使用 llm_client.AgentFactory）"""
    return {}


def _build_state_machine(state: PipelineState) -> StateMachine:
    """构建并配置状态机"""
    agents = _create_mock_agents()
    runner = StageRunner(agents)

    sm = StateMachine(
        state=state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents=agents,
    )

    # 注册 Stage 处理函数
    sm.register_handler("S1", runner.run_s1)
    sm.register_handler("S2", runner.run_s2)
    sm.register_handler("S3", runner.run_s3)
    sm.register_handler("S4", runner.run_s4)
    sm.register_handler("S6", runner.run_s6)
    sm.register_handler("S7", runner.run_s7)
    sm.register_handler("S8", runner.run_s8)

    return sm


@router.post("")
async def create_pipeline(request: PipelineRequest):
    """触发新流水线"""
    pipeline_id = str(uuid.uuid4())
    job_store[pipeline_id] = {
        "status": "queued",
        "progress": 0,
        "created_at": datetime.now().isoformat()
    }

    state = PipelineState(
        pipeline_id=pipeline_id,
        date=request.date,
        config=request.config or {}
    )

    async def run_pipeline_task():
        sm = _build_state_machine(state)
        active_state_machines[pipeline_id] = sm
        job_store[pipeline_id]["status"] = "running"
        try:
            final_state = await sm.run()
            job_store[pipeline_id]["status"] = final_state.status.value
        except Exception as e:
            job_store[pipeline_id]["status"] = "failed"
            job_store[pipeline_id]["error"] = str(e)
        finally:
            if pipeline_id in active_state_machines:
                del active_state_machines[pipeline_id]

    asyncio.create_task(run_pipeline_task())

    return {"pipeline_id": pipeline_id, "status": "queued"}


@router.get("/{pipeline_id}")
async def get_pipeline_status(pipeline_id: str):
    """查询流水线状态"""
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    return {
        "pipeline_id": pipeline_id,
        "current_stage": state.current_stage,
        "current_phase": state.current_phase.value,
        "status": state.status.value,
        "gate_results": [
            {"stage": r.stage, "status": r.status.value, "tier": r.tier, "errors": r.errors}
            for r in state.gate_results
        ],
        "retry_counts": state.retry_counts,
        "completed": state.status == StageStatus.COMPLETED,
        "total_cost": state.total_cost,
        "total_tokens": state.total_tokens,
    }


@router.get("/{pipeline_id}/state")
async def get_pipeline_state(pipeline_id: str):
    """v5.1 新增：直接返回完整状态（用于调试）"""
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return state.to_dict()


@router.get("/{pipeline_id}/products")
async def get_pipeline_products(pipeline_id: str):
    """获取产物列表"""
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return {
        "pipeline_id": pipeline_id,
        "products": list(state.products.keys()),
        "completed_stages": [
            stage for stage, product in state.products.items() if product
        ]
    }


@router.get("/{pipeline_id}/product/{stage}")
async def get_stage_product(pipeline_id: str, stage: str):
    """获取指定阶段产物"""
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    product = state.products.get(stage)
    if product is None:
        raise HTTPException(status_code=404, detail=f"Stage {stage} product not found")
    return {"pipeline_id": pipeline_id, "stage": stage, "product": product}


@router.post("/{pipeline_id}/intervention")
async def submit_intervention(pipeline_id: str, request: InterventionRequest):
    """人工干预"""
    sm = active_state_machines.get(pipeline_id)
    if not sm:
        raise HTTPException(status_code=404, detail="Pipeline not running or already completed")

    sm.submit_intervention(request.decision)
    return {"status": "intervention_recorded", "decision": request.decision}


@router.get("/{pipeline_id}/eval")
async def get_eval_report(pipeline_id: str):
    """获取 Eval 评测报告"""
    report_path = Path(f"data/eval/{pipeline_id}_report.json")
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="Eval 报告尚未生成")
    import json
    with open(report_path, 'r', encoding='utf-8') as f:
        return json.load(f)
