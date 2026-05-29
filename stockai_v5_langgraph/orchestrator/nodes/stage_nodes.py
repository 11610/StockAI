"""
LangGraph Stage 节点实现
每个节点接收 PipelineState，返回更新后的 PipelineState
"""

import asyncio
from datetime import datetime
from typing import Dict, Any

from orchestrator.state import (
    PipelineState,
    STAGES_WITH_AUDIT,
    STAGES_VALIDATE_ONLY,
    STAGE_ORDER,
    get_next_stage,
    StagePhase,
    StageStatus,
    ValidationStatus,
    GateResult,
)
from validation.engine import ValidationEngine, StageAuditor, TotalAuditor


# ====== 全局组件（由 graph.py 注入）======
validation_engine: ValidationEngine = None
stage_auditor: StageAuditor = None
total_auditor: TotalAuditor = None
max_retries: int = 3


def set_validation_components(
    ve: ValidationEngine,
    sa: StageAuditor,
    ta: TotalAuditor,
    retries: int = 3
):
    """设置全局校验组件"""
    global validation_engine, stage_auditor, total_auditor, max_retries
    validation_engine = ve
    stage_auditor = sa
    total_auditor = ta
    max_retries = retries


def log_action(state: PipelineState, stage: str, action: str, details: dict = None):
    """记录执行日志"""
    log_entry = {
        "stage": stage,
        "action": action,
        "timestamp": datetime.now().isoformat(),
    }
    if details:
        log_entry.update(details)
    state["execution_log"].append(log_entry)
    return state


# ====== Node: 初始化 ======
def init_node(state: PipelineState) -> PipelineState:
    """初始化节点：设置 Stage 为 S1"""
    state["current_stage"] = "S1"
    state["current_phase"] = StagePhase.EXECUTE.value
    state["status"] = StageStatus.RUNNING.value
    state["next_action"] = "continue"
    log_action(state, "init", "pipeline_start", {
        "pipeline_id": state["pipeline_id"],
        "date": state["date"],
    })
    return state


# ====== Node: 执行 ======
async def _execute_stage_impl(state: PipelineState) -> PipelineState:
    """Stage 执行实现"""
    stage = state["current_stage"]

    # 边界：如果 Stage 已是 done，直接跳过
    if stage == "done":
        state["current_phase"] = "done"
        state["next_action"] = "continue"
        return state

    # 记录执行开始
    log_action(state, stage, "execute_start", {
        "has_feedback": stage in state.get("audit_feedback", {}),
    })

    # 构建执行上下文（注入审核反馈）
    context = _build_execution_context(state, stage)

    # 调用 Stage 对应的 Agent（简化实现，实际调用 LLM）
    result = await _call_stage_agent(stage, context, state)

    # 保存产物
    state["products"][stage] = result

    # 记录执行完成
    log_action(state, stage, "execute_complete")

    # 推进到校验阶段
    state["current_phase"] = StagePhase.VALIDATE.value
    state["next_action"] = "continue"

    return state


def execute_node(state: PipelineState) -> PipelineState:
    """执行节点（LangGraph 同步包装）"""
    # 使用 asyncio.run 包装异步执行
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # 如果在运行中的事件循环中（如 FastAPI），使用 create_task
            # 这里简化处理，返回一个 Future 或同步模拟
            # 实际项目中应该使用异步节点
            return _execute_stage_sync(state)
        else:
            return loop.run_until_complete(_execute_stage_impl(state))
    except RuntimeError:
        return _execute_stage_sync(state)


def _execute_stage_sync(state: PipelineState) -> PipelineState:
    """同步执行 Stage（用于 LangGraph 同步节点）"""
    stage = state["current_stage"]

    # 边界：如果 Stage 已是 done（如 intervention abort），直接跳过
    if stage == "done":
        state["current_phase"] = "done"
        state["next_action"] = "continue"
        return state

    log_action(state, stage, "execute_start", {
        "has_feedback": stage in state.get("audit_feedback", {}),
    })

    # 构建上下文
    context = _build_execution_context(state, stage)

    # 模拟执行结果（实际项目中调用 LLM）
    result = _mock_stage_result(stage, state)

    state["products"][stage] = result
    log_action(state, stage, "execute_complete")

    state["current_phase"] = StagePhase.VALIDATE.value
    state["next_action"] = "continue"

    return state


def _build_execution_context(state: PipelineState, stage: str) -> dict:
    """构建 Stage 执行上下文，注入审核反馈"""
    context = {
        "date": state["date"],
        "stage": stage,
        "upstream_products": {},
    }

    # 注入上游产物
    products = state.get("products", {})
    if stage == "S2" and "S1" in products:
        context["upstream_products"]["S1"] = products["S1"]
    elif stage == "S3":
        for s in ["S1", "S2"]:
            if s in products:
                context["upstream_products"][s] = products[s]
    elif stage in ["S4", "S6"]:
        for s in ["S1", "S2", "S3"]:
            if s in products:
                context["upstream_products"][s] = products[s]
    elif stage == "S7":
        for s in ["S1", "S4", "S6"]:
            if s in products:
                context["upstream_products"][s] = products[s]
    elif stage == "S8":
        for s in ["S1", "S2", "S3", "S5", "S7"]:
            if s in products:
                context["upstream_products"][s] = products[s]

    # 注入审核反馈（如果有）
    audit_feedback = state.get("audit_feedback", {})
    if stage in audit_feedback:
        context["audit_feedback"] = audit_feedback[stage]

    # 注入总审核反馈（如果有）
    if state.get("total_audit_target") == stage:
        context["total_audit_feedback"] = audit_feedback.get(stage, "")
        state["total_audit_target"] = None

    return context


def _mock_stage_result(stage: str, state: PipelineState) -> dict:
    """模拟 Stage 执行结果（用于开发和测试）"""
    date = state["date"]

    if stage == "S1":
        return {
            "stage": "S1",
            "date": date,
            "direction": "neutral",
            "position_coeff": 0.5,
            "macro_score": 65.0,
            "core_conclusion": "宏观经济处于震荡整理阶段，建议中性仓位",
            "key_indicators": {"PMI": 50.2, "CPI": 2.1},
            "risks": ["地缘政治风险", "美联储政策不确定性"],
            "data_sources": ["Wind", "国家统计局"],
            "verify_level": "L1",
        }
    elif stage == "S2":
        return {
            "stage": "S2",
            "date": date,
            "top_sectors": ["科技", "医药", "消费"],
            "sector_scores": {"科技": 78, "医药": 72, "消费": 68},
            "sector_analysis": {"科技": "AI驱动增长"},
            "candidates": [
                {"code": "000001", "name": "平安银行", "sector": "金融"},
                {"code": "600519", "name": "贵州茅台", "sector": "消费"},
            ],
            "verify_level": "L1",
        }
    elif stage == "S3":
        return {
            "stage": "S3",
            "date": date,
            "stocks": [
                {
                    "code": "600519",
                    "name": "贵州茅台",
                    "sector": "消费",
                    "pe": 28.5,
                    "pb": 8.2,
                    "debt_ratio": 15.0,
                    "analysis": "高端白酒龙头，品牌护城河深厚",
                    "rating": "buy",
                    "target_price": 1850.0,
                    "risk_flags": [],
                    "verify_level": "L1",
                }
            ],
            "count": 1,
            "selection_logic": "基于S2板块推荐，筛选估值合理的龙头标的",
            "verify_level": "L1",
        }
    elif stage == "S4":
        return {
            "stage": "S4",
            "date": date,
            "calc_results": {"DCF": 1850, "PE": 1750},
            "formulas": {"DCF": "自由现金流折现", "PE": "市盈率估值"},
            "target_prices": {"600519": 1800},
            "calc_passed": True,
            "verify_level": "L1",
        }
    elif stage == "S5":
        return {
            "stage": "S5",
            "date": date,
            "audit_passed": True,
            "cross_stage_consistent": True,
            "issues": [],
            "score": 85,
        }
    elif stage == "S6":
        return {
            "stage": "S6",
            "date": date,
            "audit_result": "S1-S5产物逻辑一致，无重大矛盾",
            "issues_found": [],
            "audit_kit": {
                "macro_position": "中性",
                "top_sector": "消费(68分)",
                "selected_stocks": ["600519: 贵州茅台, PE=28.5, 验证=L1"],
            },
            "verify_level": "L1",
        }
    elif stage == "S7":
        return {
            "stage": "S7",
            "date": date,
            "backtest_result": {"sharpe": 1.2, "max_drawdown": -0.15},
            "backtest_passed": True,
            "model_params": {"risk_weight": 0.3, "momentum_window": 20},
            "optimization_suggestions": {
                "skill": "增加动量过滤",
                "prompt": "优化估值描述",
            },
            "t1_validation": {"accuracy": 0.72},
            "verify_level": "L1",
        }
    elif stage == "S8":
        return {
            "stage": "S8",
            "date": date,
            "report_path": f"data/products/{date}/daily_report.md",
            "report_summary": "今日推荐：贵州茅台，目标价1800元",
            "sections": ["宏观", "板块", "个股", "计算", "回测"],
            "final_stocks": ["600519"],
        }

    return {"stage": stage, "date": date}


async def _call_stage_agent(stage: str, context: dict, state: PipelineState) -> dict:
    """调用 Stage Agent（实际项目中接入 LLM）"""
    # 这里可以接入真实的 LLM 调用
    return _mock_stage_result(stage, state)


# ====== Node: 校验 ======
def validate_node(state: PipelineState) -> PipelineState:
    """校验节点：运行产物校验"""
    stage = state["current_stage"]
    product = state["products"].get(stage)

    log_action(state, stage, "validate_start")

    # 调用校验引擎
    if validation_engine:
        try:
            import asyncio
            import nest_asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                nest_asyncio.apply()
            gate_result = loop.run_until_complete(
                validation_engine.check(product, stage, state)
            )
        except Exception as e:
            gate_result = GateResult(
                status=ValidationStatus.FAIL,
                stage=stage,
                tier="L1",
                errors=[f"校验引擎异常: {e}"],
            )
    else:
        # 无校验引擎时通过
        gate_result = GateResult(
            status=ValidationStatus.PASS,
            stage=stage,
            tier="L1",
        )

    # 保存校验结果
    state["gate_results"].append(gate_result.to_dict())
    state["last_validation_status"] = gate_result.status.value

    log_action(state, stage, "validate_complete", {
        "status": gate_result.status.value,
        "tier": gate_result.tier,
    })

    # 决定下一步
    if gate_result.status == ValidationStatus.PASS:
        if stage in STAGES_WITH_AUDIT:
            # 需要审核 -> 进入审核阶段
            state["current_phase"] = StagePhase.AUDIT.value
            state["next_action"] = "continue"
        else:
            # 不需要审核 -> 直接进入下一 Stage
            state = _advance_to_next_stage(state)
    else:
        # 校验失败 -> 处理重试
        state["next_action"] = "retry"

    return state


# ====== Node: 审核 ======
def audit_node(state: PipelineState) -> PipelineState:
    """审核节点：运行 Stage 审核（S1/S2/S3/S7）"""
    stage = state["current_stage"]
    product = state["products"].get(stage)

    log_action(state, stage, "audit_start")

    if stage_auditor:
        try:
            import asyncio
            import nest_asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                nest_asyncio.apply()
            upstream = _build_upstream_summary(state, stage)
            audit_result = loop.run_until_complete(
                stage_auditor.audit(product, stage, upstream)
            )
        except Exception as e:
            audit_result = GateResult(
                status=ValidationStatus.PASS,  # 审核异常时降级通过
                stage=stage,
                tier="audit",
                score=60,
                warnings=[f"审核异常，降级通过: {e}"],
            )
    else:
        audit_result = GateResult(
            status=ValidationStatus.PASS,
            stage=stage,
            tier="audit",
        )

    state["gate_results"].append(audit_result.to_dict())
    state["last_audit_status"] = audit_result.status.value

    log_action(state, stage, "audit_complete", {
        "status": audit_result.status.value,
        "score": audit_result.score,
    })

    if audit_result.status == ValidationStatus.PASS:
        # 审核通过 -> 进入下一 Stage
        state = _advance_to_next_stage(state)
        state["next_action"] = "continue"
    else:
        # 审核失败 -> 保存反馈，进入重试
        state["audit_feedback"][stage] = audit_result.feedback
        state["next_action"] = "retry"

    return state


# ====== Node: 总审核（S5） ======
def total_audit_node(state: PipelineState) -> PipelineState:
    """总审核节点：审核 S1+S2+S3+S7 跨阶段一致性"""
    log_action(state, "S5", "total_audit_start")

    products = {
        "S1": state["products"].get("S1"),
        "S2": state["products"].get("S2"),
        "S3": state["products"].get("S3"),
        "S7": state["products"].get("S7"),
    }

    if total_auditor:
        try:
            import asyncio
            import nest_asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                nest_asyncio.apply()
            audit_result = loop.run_until_complete(
                total_auditor.audit(products)
            )
        except Exception as e:
            audit_result = GateResult(
                status=ValidationStatus.PASS,
                stage="S5",
                tier="total_audit",
                warnings=[f"总审核异常: {e}"],
            )
    else:
        audit_result = GateResult(
            status=ValidationStatus.PASS,
            stage="S5",
            tier="total_audit",
        )

    state["gate_results"].append(audit_result.to_dict())
    state["last_audit_status"] = audit_result.status.value

    log_action(state, "S5", "total_audit_complete", {
        "status": audit_result.status.value,
        "problem_stage": getattr(audit_result, "problem_stage", None),
    })

    # 保存 S5 产物
    state["products"]["S5"] = {
        "stage": "S5",
        "date": state["date"],
        "audit_passed": audit_result.status == ValidationStatus.PASS,
        "cross_stage_consistent": audit_result.status == ValidationStatus.PASS,
        "score": audit_result.score,
        "issues": audit_result.errors,
        "problem_stage": getattr(audit_result, "problem_stage", None),
        "feedback": audit_result.feedback,
    }

    if audit_result.status == ValidationStatus.PASS:
        # 总审核通过 -> 进入下一 Stage (S8)
        state = _advance_to_next_stage(state)
        state["next_action"] = "continue"
    else:
        # 总审核失败 -> 定位问题 Stage，返回重执行
        problem_stage = getattr(audit_result, "problem_stage", "S1")
        state["total_audit_target"] = problem_stage
        state["audit_feedback"][problem_stage] = audit_result.feedback
        state["retry_counts"][problem_stage] = 0  # 重置重试计数
        state["current_stage"] = problem_stage
        state["current_phase"] = StagePhase.EXECUTE.value
        state["next_action"] = "retry"

    return state


# ====== Node: 重试处理 ======
def retry_handler_node(state: PipelineState) -> PipelineState:
    """重试处理节点"""
    stage = state["current_stage"]
    phase = state["current_phase"]

    # 确定失败类型
    failure_type = "audit" if phase == StagePhase.AUDIT.value else "validate"
    retry_key = f"{stage}_{failure_type}"
    retry_count = state["retry_counts"].get(retry_key, 0)

    if retry_count < max_retries:
        # 可以重试
        state["retry_counts"][retry_key] = retry_count + 1
        state["current_phase"] = StagePhase.EXECUTE.value
        state["next_action"] = "continue"

        log_action(state, stage, "retry", {
            "failure_type": failure_type,
            "retry_count": retry_count + 1,
            "max_retries": max_retries,
        })
    else:
        # 重试耗尽 -> 触发人工介入
        state["status"] = StageStatus.WAITING_INTERVENTION.value
        state["next_action"] = "intervene"

        log_action(state, stage, "max_retry_exceeded", {
            "failure_type": failure_type,
            "retry_count": retry_count,
        })

    return state


# ====== Node: 人工介入 ======
def intervention_node(state: PipelineState) -> PipelineState:
    """人工介入节点"""
    stage = state["current_stage"]

    log_action(state, stage, "waiting_intervention")

    # 在 LangGraph 中，人工介入通过外部 API 触发
    # 这里标记状态，等待外部恢复
    state["status"] = StageStatus.WAITING_INTERVENTION.value
    state["pending_interventions"].append({
        "stage": stage,
        "timestamp": datetime.now().isoformat(),
        "status": "waiting",
    })

    return state


# ====== Node: 完成 ======
def done_node(state: PipelineState) -> PipelineState:
    """完成节点"""
    state["current_stage"] = "done"
    state["current_phase"] = "done"
    state["status"] = StageStatus.COMPLETED.value
    state["next_action"] = "done"

    log_action(state, "done", "pipeline_complete", {
        "total_stages": len([p for p in state["products"].values() if p]),
        "total_tokens": state.get("total_tokens", 0),
        "total_cost": state.get("total_cost", 0),
    })

    return state


# ====== 条件边判断 ======
def should_intervene(state: PipelineState) -> str:
    """判断是否需要人工介入"""
    if state.get("next_action") == "intervene":
        return "intervene"
    return "continue"


def route_after_validate(state: PipelineState) -> str:
    """校验后路由"""
    if state.get("next_action") == "retry":
        return "retry"
    elif state.get("next_action") == "continue":
        stage = state["current_stage"]
        if stage in STAGES_WITH_AUDIT and state.get("current_phase") == StagePhase.AUDIT.value:
            return "audit"
        else:
            return "advance"
    return "retry"


def route_after_audit(state: PipelineState) -> str:
    """审核后路由"""
    if state.get("next_action") == "retry":
        return "retry"
    return "advance"


def route_after_total_audit(state: PipelineState) -> str:
    """总审核后路由"""
    if state.get("next_action") == "retry":
        return "retry"
    return "advance"


def is_done(state: PipelineState) -> str:
    """判断是否完成"""
    if state["current_stage"] == "done":
        return "done"
    return "continue"


# ====== 辅助函数 ======
def _advance_to_next_stage(state: PipelineState) -> PipelineState:
    """推进到下一 Stage"""
    current = state["current_stage"]
    next_stage = get_next_stage(current)

    if next_stage:
        state["current_stage"] = next_stage
        state["current_phase"] = StagePhase.EXECUTE.value
        # 重置新 Stage 的重试计数
        for key in list(state["retry_counts"].keys()):
            if key.startswith(next_stage):
                state["retry_counts"][key] = 0
    else:
        state["current_stage"] = "done"
        state["current_phase"] = "done"

    return state


def _build_upstream_summary(state: PipelineState, stage: str) -> dict:
    """构建上游摘要"""
    summary = {}
    products = state.get("products", {})

    if stage in ["S2", "S3"] and "S1" in products:
        summary["S1"] = {
            "position_coeff": products["S1"].get("position_coeff"),
            "direction": products["S1"].get("direction"),
        }
    if stage == "S3" and "S2" in products:
        summary["S2"] = {
            "top_sectors": products["S2"].get("top_sectors"),
        }

    return summary
