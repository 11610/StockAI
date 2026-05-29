"""
StockAI v5 - LangGraph StateGraph 定义
严格对照架构方案 v5.1 的 Stage 内循环设计

图结构（简化版，无 advance 中间节点）：
  init -> execute -> validate -> [audit | execute | retry_handler]
  audit -> [execute | retry_handler]
  total_audit -> [execute | retry_handler]
  retry_handler -> [execute | intervention]
  intervention -> execute
  execute(stage=done) -> done -> END
"""

from typing import Literal

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from orchestrator.state import PipelineState, STAGES_WITH_AUDIT, StagePhase
from orchestrator.nodes.stage_nodes import (
    init_node,
    execute_node,
    validate_node,
    audit_node,
    total_audit_node,
    retry_handler_node,
    intervention_node,
    done_node,
    set_validation_components,
)
from validation.engine import ValidationEngine, StageAuditor, TotalAuditor


def build_graph(
    validation_engine: ValidationEngine = None,
    stage_auditor: StageAuditor = None,
    total_auditor: TotalAuditor = None,
    max_retries: int = 3,
) -> StateGraph:
    """
    构建 StockAI LangGraph StateGraph。
    严格映射架构方案中的 Stage 内循环：
      EXECUTE -> VALIDATE -> [AUDIT | 下一 Stage EXECUTE | 重试]
    """
    set_validation_components(validation_engine, stage_auditor, total_auditor, max_retries)

    builder = StateGraph(PipelineState)

    # ====== 节点 ======
    builder.add_node("init", init_node)
    builder.add_node("execute", execute_node)
    builder.add_node("validate", validate_node)
    builder.add_node("audit", audit_node)
    builder.add_node("total_audit", total_audit_node)
    builder.add_node("retry_handler", retry_handler_node)
    builder.add_node("intervention", intervention_node)
    builder.add_node("done", done_node)

    # ====== 边 ======
    builder.set_entry_point("init")
    builder.add_edge("init", "execute")
    builder.add_edge("execute", "validate")

    # validate 后路由：
    #   - audit:   校验通过且 Stage 需要审核 (S1/S2/S3/S7)
    #   - execute: 校验通过且不需要审核 -> 直接执行下一 Stage
    #              或 current_stage == "done" -> 执行 done 节点
    #   - retry:   校验失败
    builder.add_conditional_edges(
        "validate",
        _route_after_validate,
        {
            "audit": "audit",
            "execute": "execute",
            "done": "done",
            "retry": "retry_handler",
        }
    )

    # audit 后路由：
    #   - execute:      审核通过 -> 执行下一 Stage（S1/S2/S3 的 audit 通过）
    #   - total_audit:  S7 audit 通过后进入 S5 总审核
    #   - retry:        审核失败
    builder.add_conditional_edges(
        "audit",
        _route_after_audit,
        {
            "execute": "execute",
            "total_audit": "total_audit",
            "retry": "retry_handler",
        }
    )

    # total_audit 后路由：
    #   - execute: 总审核通过 -> 执行 S8
    #   - retry:   总审核失败 -> 回到问题 Stage
    builder.add_conditional_edges(
        "total_audit",
        _route_after_total_audit,
        {
            "execute": "execute",
            "retry": "retry_handler",
        }
    )

    # retry_handler 后路由：
    #   - execute:     重试次数未达上限 -> 回到当前 Stage 重新执行
    #   - intervention: 重试耗尽 -> 人工介入
    builder.add_conditional_edges(
        "retry_handler",
        _route_after_retry,
        {
            "execute": "execute",
            "intervention": "intervention",
        }
    )

    # 人工介入后恢复执行
    builder.add_edge("intervention", "execute")

    # done -> END
    builder.add_edge("done", END)

    # 编译（内存 checkpoint，生产环境可换 SQLite/Redis）
    checkpointer = MemorySaver()
    graph = builder.compile(checkpointer=checkpointer)
    return graph


# ====== 条件边路由函数 ======

def _route_after_validate(state: PipelineState) -> Literal["audit", "execute", "done", "retry"]:
    """
    validate 节点后的条件路由。

    - 校验失败 -> retry
    - 校验通过且 Stage 需要审核 -> audit
    - 校验通过且 Stage 不需要审核 -> execute (下一 Stage，或 done)
    """
    if state.get("next_action") == "retry":
        return "retry"

    stage = state["current_stage"]
    phase = state.get("current_phase", "")

    # S8 validate 通过后进入 done
    if stage == "done":
        return "done"

    # 需要审核的 Stage 且当前 phase 已推进到 AUDIT
    if stage in STAGES_WITH_AUDIT and phase == StagePhase.AUDIT.value:
        return "audit"

    # 不需要审核的 Stage -> 直接执行下一 Stage
    return "execute"


def _route_after_audit(state: PipelineState) -> Literal["execute", "total_audit", "retry"]:
    """audit 节点后的条件路由"""
    if state.get("next_action") == "retry":
        return "retry"
    # S7 audit 通过后进入 S5 total_audit
    if state["current_stage"] == "S5":
        return "total_audit"
    return "execute"


def _route_after_total_audit(state: PipelineState) -> Literal["execute", "retry"]:
    """total_audit 节点后的条件路由"""
    return "retry" if state.get("next_action") == "retry" else "execute"


def _route_after_retry(state: PipelineState) -> Literal["execute", "intervention"]:
    """retry_handler 节点后的条件路由"""
    return "intervention" if state.get("next_action") == "intervene" else "execute"
