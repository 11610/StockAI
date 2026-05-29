"""
Pipeline API 路由
"""

import uuid
import asyncio
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks

from api.schemas import PipelineRequest, PipelineResponse, PipelineStatusResponse, InterventionRequest
from api.dependencies import get_checkpoint_manager, get_validation_engine, get_stage_auditor, get_total_auditor
from agent_runtime.checkpoint import CheckpointManager
from validation.engine import ValidationEngine, StageAuditor, TotalAuditor
from orchestrator.state import PipelineState, create_initial_state, StageStatus
from orchestrator.graph import build_graph


router = APIRouter(prefix="/api/v1/pipeline", tags=["pipeline"])

# 内存中的任务状态（生产环境用 Redis）
job_store: dict[str, dict] = {}

# 活跃的状态机实例
active_graphs: dict[str, any] = {}


@router.post("", response_model=PipelineResponse)
async def create_pipeline(
    request: PipelineRequest,
    background_tasks: BackgroundTasks,
    checkpoint_mgr: CheckpointManager = Depends(get_checkpoint_manager),
    validation_engine: ValidationEngine = Depends(get_validation_engine),
    stage_auditor: StageAuditor = Depends(get_stage_auditor),
    total_auditor: TotalAuditor = Depends(get_total_auditor),
):
    """触发新流水线"""
    pipeline_id = str(uuid.uuid4())
    job_store[pipeline_id] = {"status": "queued", "progress": 0, "created_at": datetime.now().isoformat()}

    # 创建初始状态
    config = request.config or {}
    config["yolo_mode"] = request.yolo_mode

    state = create_initial_state(
        pipeline_id=pipeline_id,
        date=request.date,
        config=config,
    )

    # 保存初始 checkpoint
    checkpoint_mgr.save(state)

    # 构建图
    graph = build_graph(
        validation_engine=validation_engine,
        stage_auditor=stage_auditor,
        total_auditor=total_auditor,
        max_retries=3,
    )
    active_graphs[pipeline_id] = graph

    # 后台启动图执行
    asyncio.create_task(
        run_pipeline_async(pipeline_id, state, graph, checkpoint_mgr)
    )

    return PipelineResponse(
        pipeline_id=pipeline_id,
        status="queued",
        message="Pipeline started successfully",
    )


async def run_pipeline_async(
    pipeline_id: str,
    state: PipelineState,
    graph,
    checkpoint_mgr: CheckpointManager,
):
    """异步执行流水线"""
    job_store[pipeline_id]["status"] = "running"

    try:
        # LangGraph 执行
        config = {"configurable": {"thread_id": pipeline_id}}
        final_state = None

        # 逐步执行图节点，保存中间状态
        for event in graph.stream(state, config):
            # event 是状态更新
            if isinstance(event, dict):
                final_state = event
                checkpoint_mgr.save(event)
            elif isinstance(event, tuple) and len(event) == 2:
                node_name, node_state = event
                final_state = node_state
                checkpoint_mgr.save(node_state)

                # 更新 job_store
                current_stage = node_state.get("current_stage", "unknown")
                current_phase = node_state.get("current_phase", "unknown")
                status = node_state.get("status", "running")

                job_store[pipeline_id].update({
                    "status": status,
                    "current_stage": current_stage,
                    "current_phase": current_phase,
                })

        if final_state:
            job_store[pipeline_id]["status"] = final_state.get("status", "completed")
            job_store[pipeline_id]["completed"] = True

    except Exception as e:
        job_store[pipeline_id]["status"] = "failed"
        job_store[pipeline_id]["error"] = str(e)
        raise


@router.get("/{pipeline_id}", response_model=PipelineStatusResponse)
async def get_pipeline_status(
    pipeline_id: str,
    checkpoint_mgr: CheckpointManager = Depends(get_checkpoint_manager),
):
    """查询流水线状态"""
    # 从 checkpoint 读取最新状态
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    gate_results = state.get("gate_results", [])
    gate_summary = [
        {"stage": r.get("stage"), "status": r.get("status"), "errors": r.get("errors", [])}
        for r in gate_results
    ]

    return PipelineStatusResponse(
        pipeline_id=pipeline_id,
        current_stage=state.get("current_stage", "unknown"),
        current_phase=state.get("current_phase", "unknown"),
        status=state.get("status", "unknown"),
        completed=state.get("status") == StageStatus.COMPLETED.value,
        retry_counts=state.get("retry_counts", {}),
        gate_summary=gate_summary,
    )


@router.get("/{pipeline_id}/state")
async def get_pipeline_state(
    pipeline_id: str,
    checkpoint_mgr: CheckpointManager = Depends(get_checkpoint_manager),
):
    """获取完整状态（JSON checkpoint，用于调试）"""
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return state


@router.get("/{pipeline_id}/products")
async def get_pipeline_products(
    pipeline_id: str,
    checkpoint_mgr: CheckpointManager = Depends(get_checkpoint_manager),
):
    """获取产物列表"""
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return {
        "pipeline_id": pipeline_id,
        "products": state.get("products", {}),
    }


@router.get("/{pipeline_id}/product/{stage}")
async def get_stage_product(
    pipeline_id: str,
    stage: str,
    checkpoint_mgr: CheckpointManager = Depends(get_checkpoint_manager),
):
    """获取指定阶段产物"""
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    product = state.get("products", {}).get(stage)
    if not product:
        raise HTTPException(status_code=404, detail=f"Product for stage {stage} not found")

    return {
        "pipeline_id": pipeline_id,
        "stage": stage,
        "product": product,
    }


@router.post("/{pipeline_id}/intervention")
async def submit_intervention(
    pipeline_id: str,
    request: InterventionRequest,
    checkpoint_mgr: CheckpointManager = Depends(get_checkpoint_manager),
):
    """人工干预（校验失败后）"""
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    if state.get("status") != StageStatus.WAITING_INTERVENTION.value:
        raise HTTPException(status_code=400, detail="Pipeline is not waiting for intervention")

    # 记录干预决策
    state["pending_interventions"].append({
        "stage": state.get("current_stage"),
        "decision": request.decision,
        "comment": request.comment,
        "modified_product": request.modified_product,
        "timestamp": datetime.now().isoformat(),
    })

    if request.decision == "abort":
        state["status"] = StageStatus.FAILED.value
        state["current_stage"] = "done"
    elif request.decision == "override" and request.modified_product:
        # 用户覆盖产物
        current_stage = state.get("current_stage")
        state["products"][current_stage] = request.modified_product
        state["status"] = StageStatus.RUNNING.value
        state["current_phase"] = "execute"
        state["next_action"] = "continue"
        # 标记为 user_override
        state["gate_results"].append({
            "status": "user_override",
            "stage": current_stage,
            "tier": "intervention",
            "errors": [],
            "warnings": [],
            "checked_at": datetime.now().isoformat(),
        })
    elif request.decision == "continue":
        # 继续执行（重置重试计数）
        state["status"] = StageStatus.RUNNING.value
        state["current_phase"] = "execute"
        state["next_action"] = "continue"
        current_stage = state.get("current_stage")
        for key in list(state.get("retry_counts", {}).keys()):
            if key.startswith(current_stage):
                state["retry_counts"][key] = 0

    # 保存更新后的状态
    checkpoint_mgr.save(state)

    # 更新 job_store
    job_store[pipeline_id]["status"] = state["status"]

    return {"status": "intervention_recorded", "decision": request.decision}
