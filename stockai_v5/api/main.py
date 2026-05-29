"""FastAPI 服务层 —— StockAI v5.1 HTTP API"""
from __future__ import annotations
import asyncio
import uuid
from typing import Dict, Any, Optional
from datetime import datetime

import logging
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from stockai_v5.orchestrator.state import PipelineState, StageStatus, StagePhase
from stockai_v5.orchestrator.state_machine import StateMachine
from stockai_v5.validation.engine import ValidationEngine
from stockai_v5.validation.auditor import StageAuditor, TotalAuditor
from stockai_v5.orchestrator.handlers.stage_runner import StageRunners
from stockai_v5.agent_runtime.checkpoint import CheckpointManager
from stockai_v5.eval.trajectory_evaluator import TrajectoryEvaluator
from stockai_v5.config import get_config
from stockai_v5.agent_runtime.anthropic_adapter import AnthropicAdapter
from stockai_v5.agent_runtime.agent_adapter import set_default_adapter

logger = logging.getLogger("stockai.api")

cfg = get_config().api
app = FastAPI(title=cfg.title, version=cfg.version)


@app.on_event("startup")
async def _startup():
    """应用启动时切换为 Anthropic SDK 适配器"""
    set_default_adapter(AnthropicAdapter())
    logger.info("API 服务启动，已切换为 AnthropicAdapter")

# 内存中的任务状态（生产环境用 Redis）
job_store: Dict[str, Dict[str, Any]] = {}

# 并发控制信号量
_concurrent_semaphore = asyncio.Semaphore(cfg.max_concurrent_jobs)

# 全局组件
checkpoint_mgr = CheckpointManager()
validation_engine = ValidationEngine.build_default()

# ==== 请求/响应模型 ====

import re

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class PipelineRequest(BaseModel):
    date: str = Field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    config: Optional[Dict[str, Any]] = Field(default_factory=dict)

    @field_validator("date")
    @classmethod
    def _validate_date(cls, v: str) -> str:
        if not _DATE_RE.match(v):
            raise ValueError("date 格式必须为 YYYY-MM-DD")
        return v

class PipelineResponse(BaseModel):
    pipeline_id: str
    status: str
    current_stage: Optional[str] = None

class InterventionRequest(BaseModel):
    decision: str  # "continue" 或 "abort"

class EvalReport(BaseModel):
    pipeline_id: str
    stage_order_valid: bool
    validation_trigger_rate: float
    retry_distribution: Dict[str, int]

# ==== 辅助函数 ====

def build_state_machine(state: PipelineState) -> StateMachine:
    """构建配置完整的状态机实例"""
    return StateMachine(
        state=state,
        validation_engine=validation_engine,
        stage_runners=StageRunners.get_all(),
        stage_auditors={
            "S1": StageAuditor("S1").audit,
            "S2": StageAuditor("S2").audit,
            "S3": StageAuditor("S3").audit,
            "S7": StageAuditor("S7").audit,
        },
        total_auditor=TotalAuditor().audit,
    )

# ==== API 端点 ====

@app.post("/api/v1/pipeline", response_model=PipelineResponse)
async def create_pipeline(request: PipelineRequest, background_tasks: BackgroundTasks):
    """创建新的流水线任务"""
    pipeline_id = str(uuid.uuid4())
    job_store[pipeline_id] = {"status": "queued", "progress": 0}

    state = PipelineState(
        pipeline_id=pipeline_id,
        date=request.date,
        config=request.config or {}
    )

    # 后台启动状态机（受并发信号量限制）
    async def run_pipeline():
        async with _concurrent_semaphore:
            job_store[pipeline_id]["status"] = "running"
            try:
                sm = build_state_machine(state)
                final_state = await sm.run()
                job_store[pipeline_id]["status"] = final_state.status.value
                job_store[pipeline_id]["result"] = final_state.to_dict()
                # 保存 checkpoint
                checkpoint_mgr.save(final_state)
            except Exception as e:
                job_store[pipeline_id]["status"] = "error"
                job_store[pipeline_id]["error"] = str(e)
                # 保存失败状态 checkpoint，便于排查
                try:
                    checkpoint_mgr.save(state)
                except Exception:
                    pass

    asyncio.create_task(run_pipeline())

    return PipelineResponse(
        pipeline_id=pipeline_id,
        status="queued",
        current_stage="S1"
    )

@app.get("/api/v1/pipeline/{pipeline_id}", response_model=PipelineResponse)
async def get_pipeline(pipeline_id: str):
    """查询流水线状态"""
    if pipeline_id not in job_store:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    job = job_store[pipeline_id]
    result = PipelineResponse(
        pipeline_id=pipeline_id,
        status=job.get("status", "unknown")
    )

    if "result" in job:
        result.current_stage = job["result"].get("current_stage")

    return result

@app.get("/api/v1/pipeline/{pipeline_id}/state")
async def get_pipeline_state(pipeline_id: str):
    """获取完整 JSON checkpoint（白盒设计展示）"""
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Checkpoint not found")
    return state.to_dict()

@app.post("/api/v1/pipeline/{pipeline_id}/intervention")
async def submit_intervention(pipeline_id: str, request: InterventionRequest):
    """提交人工介入决策"""
    if pipeline_id not in job_store:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    # 从 checkpoint 恢复状态
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Checkpoint not found")

    if state.status != StageStatus.WAITING_INTERVENTION:
        raise HTTPException(status_code=400, detail="Pipeline is not waiting for intervention")

    # 重建状态机并提交决策
    sm = build_state_machine(state)
    sm.submit_intervention(request.decision)

    # 保存更新后的状态
    checkpoint_mgr.save(state)
    job_store[pipeline_id]["status"] = state.status.value

    return {"pipeline_id": pipeline_id, "decision": request.decision, "status": state.status.value}

@app.get("/api/v1/pipeline/{pipeline_id}/eval")
async def get_eval_report(pipeline_id: str):
    """获取 Eval 评测报告"""
    if pipeline_id not in job_store:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        raise HTTPException(status_code=404, detail="Checkpoint not found")

    # 使用 TrajectoryEvaluator 进行轨迹评估
    evaluator = TrajectoryEvaluator()
    eval_result = evaluator.evaluate(state.execution_log)

    retries = [e for e in state.execution_log if e["action"] == "retry"]
    retry_dist = {}
    for e in retries:
        stage = e.get("stage", "unknown")
        retry_dist[stage] = retry_dist.get(stage, 0) + 1

    validations = [e for e in state.execution_log if e["action"] == "validate_start"]
    stages = [e["stage"] for e in state.execution_log if e["action"] == "execute_start"]
    validation_trigger_rate = len(validations) / len(stages) if stages else 0.0

    return EvalReport(
        pipeline_id=pipeline_id,
        stage_order_valid=eval_result["passed"] and not any("顺序" in i for i in eval_result["issues"]),
        validation_trigger_rate=validation_trigger_rate,
        retry_distribution=retry_dist
    )

@app.get("/api/v1/pipelines")
async def list_pipelines():
    """列出所有历史流水线记录（从 checkpoint 目录读取）"""
    checkpoints = checkpoint_mgr.list_all()
    result = []

    for pipeline_id, filepath in checkpoints.items():
        try:
            state = checkpoint_mgr.load(pipeline_id)
            if state:
                products = state.products or {}
                s8 = products.get("S8", {})
                s1 = products.get("S1", {})
                # 使用报告摘要或宏观方向作为简述
                summary = s8.get("summary", "")
                if not summary and s1:
                    dir_map = {"bull": "看多", "bear": "看空", "neutral": "震荡"}
                    summary = f"{dir_map.get(s1.get('direction', ''), s1.get('direction', ''))} 仓位{s1.get('position_coeff', 0) * 100:.0f}%"

                result.append({
                    "pipeline_id": pipeline_id,
                    "date": state.date,
                    "status": state.status.value,
                    "current_stage": state.current_stage,
                    "summary": summary,
                    "updated_at": os.path.getmtime(filepath) * 1000,
                })
        except Exception:
            # 跳过损坏的 checkpoint
            continue

    # 按更新时间倒序排列
    result.sort(key=lambda x: x["updated_at"], reverse=True)
    return result


@app.get("/api/v1/health")
async def health_check():
    """健康检查"""
    return {"status": "ok", "version": "5.1.0"}


# 挂载前端静态文件（放在所有 API 路由之后，避免冲突）
web_dir = Path(__file__).parent.parent / "web"
if web_dir.exists():
    app.mount("/", StaticFiles(directory=str(web_dir), html=True), name="web")
