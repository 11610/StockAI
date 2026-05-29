#!/usr/bin/env python3
"""StockAI v5.1 CLI 入口"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
import argparse
import logging
from datetime import datetime

from stockai_v5.orchestrator.state import PipelineState, StageStatus
from stockai_v5.orchestrator.state_machine import StateMachine
from stockai_v5.validation.engine import ValidationEngine
from stockai_v5.validation.auditor import StageAuditor, TotalAuditor
from stockai_v5.orchestrator.handlers.stage_runner import StageRunners
from stockai_v5.agent_runtime.checkpoint import CheckpointManager
from stockai_v5.agent_runtime.anthropic_adapter import AnthropicAdapter
from stockai_v5.agent_runtime.agent_adapter import set_default_adapter

# 切换为 Anthropic SDK 适配器（通过 Anthropic 协议调用 Kimi Code）
set_default_adapter(AnthropicAdapter())

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("stockai.cli")


def build_state_machine(state: PipelineState) -> StateMachine:
    """构建完整配置的状态机"""
    engine = ValidationEngine.build_default()

    return StateMachine(
        state=state,
        validation_engine=engine,
        stage_runners=StageRunners.get_all(),
        stage_auditors={
            "S1": StageAuditor("S1").audit,
            "S2": StageAuditor("S2").audit,
            "S3": StageAuditor("S3").audit,
            "S7": StageAuditor("S7").audit,
        },
        total_auditor=TotalAuditor().audit,
        max_retries=3
    )


async def run_pipeline(date: str, yolo: bool = False):
    """运行流水线"""
    if not yolo:
        logger.info("[StockAI v5.1] 启动流水线，日期: %s", date)
    else:
        logger.info("[StockAI v5.1] 静默模式启动流水线，日期: %s", date)

    state = PipelineState(date=date)
    sm = build_state_machine(state)

    final_state = await sm.run()

    # 保存 checkpoint
    mgr = CheckpointManager()
    path = mgr.save(final_state)

    if not yolo:
        logger.info("流水线状态: %s", final_state.status.value)
        logger.info("Checkpoint: %s", path)

        if final_state.status == StageStatus.COMPLETED:
            logger.info("各 Stage 产物:")
            for stage, product in final_state.products.items():
                logger.info("  %s: %s", stage, list(product.keys()))

        # 执行摘要
        log = final_state.execution_log
        retries = sum(1 for e in log if e["action"] == "retry")
        audits = sum(1 for e in log if e["action"] == "audit_start")
        logger.info("执行摘要: %d 条日志, %d 次重试, %d 次审核", len(log), retries, audits)
    else:
        logger.info("流水线完成: %s", final_state.status.value)

    return final_state


def main():
    parser = argparse.ArgumentParser(description="StockAI v5.1 Agent Pipeline")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"), help="分析日期")
    parser.add_argument("--yolo", action="store_true", help="跳过详细输出，静默执行")
    args = parser.parse_args()

    asyncio.run(run_pipeline(args.date, args.yolo))


if __name__ == "__main__":
    main()
