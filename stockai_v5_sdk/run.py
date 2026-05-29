"""
CLI 入口 —— StockAI v5.1 命令行运行。
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
import argparse
import json
from datetime import datetime

from stockai_v5_sdk.agent_runtime.schemas.state import PipelineState, StageStatus, StagePhase
from stockai_v5_sdk.agent_runtime.checkpoint import CheckpointManager
from stockai_v5_sdk.validation.engine import ValidationEngine
from stockai_v5_sdk.orchestrator.state_machine import StateMachine
from stockai_v5_sdk.orchestrator.handlers.stage_runner import StageRunner


def create_mock_agents():
    """创建 Mock Agent"""
    return {}


def build_state_machine(state: PipelineState) -> StateMachine:
    """构建状态机"""
    agents = create_mock_agents()
    runner = StageRunner(agents)
    checkpoint_mgr = CheckpointManager()
    validation_engine = ValidationEngine()

    sm = StateMachine(
        state=state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents=agents,
    )

    sm.register_handler("S1", runner.run_s1)
    sm.register_handler("S2", runner.run_s2)
    sm.register_handler("S3", runner.run_s3)
    sm.register_handler("S4", runner.run_s4)
    sm.register_handler("S6", runner.run_s6)
    sm.register_handler("S7", runner.run_s7)
    sm.register_handler("S8", runner.run_s8)

    return sm


async def run_pipeline(date: str, resume_id: str = None, start_stage: str = None):
    """运行流水线"""
    checkpoint_mgr = CheckpointManager()

    if resume_id:
        # 从断点恢复
        state = checkpoint_mgr.load(resume_id)
        if not state:
            print(f"错误: 找不到 checkpoint {resume_id}")
            return
        print(f"从断点恢复: {resume_id}, 当前 Stage: {state.current_stage}")
    else:
        state = PipelineState(
            pipeline_id=f"cli-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
            date=date
        )
        if start_stage:
            state.current_stage = start_stage
            state.current_phase = StagePhase.EXECUTE
        print(f"启动新流水线: {state.pipeline_id}, 日期: {date}")

    sm = build_state_machine(state)
    final_state = await sm.run()

    print(f"\n流水线完成!")
    print(f"  Pipeline ID: {final_state.pipeline_id}")
    print(f"  最终状态: {final_state.status.value}")
    print(f"  产物 Stage: {list(final_state.products.keys())}")
    print(f"  总 Token: {final_state.total_tokens}")
    print(f"  总成本: CNY {final_state.total_cost:.2f}")
    print(f"  Checkpoint: data/checkpoint/{final_state.pipeline_id}.json")


async def list_checkpoints():
    """列出所有可恢复的流水线"""
    checkpoint_mgr = CheckpointManager()
    checkpoints = checkpoint_mgr.list_checkpoints()
    print(f"可恢复的流水线 ({len(checkpoints)} 个):")
    for cp in checkpoints:
        print(f"  - {cp}")


async def show_state(pipeline_id: str):
    """显示流水线状态"""
    checkpoint_mgr = CheckpointManager()
    state = checkpoint_mgr.load(pipeline_id)
    if not state:
        print(f"错误: 找不到流水线 {pipeline_id}")
        return

    print(json.dumps(state.to_dict(), ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description="StockAI v5.1 CLI")
    parser.add_argument("--date", type=str, default=datetime.now().strftime("%Y-%m-%d"),
                        help="分析日期 (默认: 今天)")
    parser.add_argument("--resume", type=str, help="从指定 pipeline_id 恢复")
    parser.add_argument("--start", type=str, help="从指定 Stage 开始 (如 S3)")
    parser.add_argument("--list", action="store_true", help="列出所有可恢复的流水线")
    parser.add_argument("--show", type=str, help="显示指定流水线状态")
    parser.add_argument("--yolo", action="store_true", help="YOLO 模式 (跳过校验)")

    args = parser.parse_args()

    if args.list:
        asyncio.run(list_checkpoints())
    elif args.show:
        asyncio.run(show_state(args.show))
    else:
        asyncio.run(run_pipeline(
            date=args.date,
            resume_id=args.resume,
            start_stage=args.start
        ))


if __name__ == "__main__":
    main()
