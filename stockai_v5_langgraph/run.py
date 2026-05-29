#!/usr/bin/env python3
"""
StockAI v5 - CLI 入口
命令行运行 LangGraph Pipeline

用法:
    python run.py --date 2026-05-29
    python run.py --date 2026-05-29 --resume {pipeline_id}
    python run.py --date 2026-05-29 --start S3
    python run.py --date 2026-05-29 --yolo
"""

import argparse
import asyncio
import uuid
import json
from datetime import datetime

from orchestrator.state import create_initial_state, PipelineState, StageStatus
from orchestrator.graph import build_graph
from validation.engine import ValidationEngine, StageAuditor, TotalAuditor
from agent_runtime.checkpoint import CheckpointManager
from eval.evaluator import Evaluator


def parse_args():
    parser = argparse.ArgumentParser(description="StockAI Pipeline v5.0 (LangGraph)")
    parser.add_argument("--date", required=True, help="分析日期 (YYYY-MM-DD)")
    parser.add_argument("--resume", help="从 checkpoint 恢复")
    parser.add_argument("--start", default="S1", help="起始 Stage (S1-S8)")
    parser.add_argument("--yolo", action="store_true", help="YOLO 模式：跳过校验")
    parser.add_argument("--eval", action="store_true", help="执行后运行 Eval")
    parser.add_argument("--output", default="stdout", help="输出方式: stdout / file")
    return parser.parse_args()


def print_banner():
    print("=" * 60)
    print("  StockAI Pipeline v5.0 (LangGraph)")
    print("  基于 LangGraph 的金融分析 Agent 流水线")
    print("=" * 60)


def print_state(state: PipelineState):
    """打印状态摘要"""
    print(f"\n--- Pipeline 状态 ---")
    print(f"  ID: {state['pipeline_id']}")
    print(f"  日期: {state['date']}")
    print(f"  当前 Stage: {state['current_stage']}")
    print(f"  当前 Phase: {state['current_phase']}")
    print(f"  状态: {state['status']}")
    print(f"  产物数: {len(state['products'])}")
    print(f"  校验结果数: {len(state['gate_results'])}")
    print(f"  重试计数: {state['retry_counts']}")


def print_products(state: PipelineState):
    """打印产物摘要"""
    print(f"\n--- 产物摘要 ---")
    for stage, product in state.get("products", {}).items():
        if isinstance(product, dict):
            print(f"  {stage}: {product.get('core_conclusion', product.get('report_summary', 'N/A'))[:50]}...")


def save_products(state: PipelineState):
    """保存产物到文件"""
    date = state["date"]
    output_dir = f"data/products/{date}"
    import os
    os.makedirs(output_dir, exist_ok=True)

    for stage, product in state.get("products", {}).items():
        filepath = f"{output_dir}/{stage}.json"
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(product, f, ensure_ascii=False, indent=2)
        print(f"  已保存: {filepath}")


async def run_pipeline(args):
    """运行流水线"""
    checkpoint_mgr = CheckpointManager()
    validation_engine = ValidationEngine()
    stage_auditor = StageAuditor()
    total_auditor = TotalAuditor()

    pipeline_id = args.resume or str(uuid.uuid4())

    if args.resume:
        # 从 checkpoint 恢复
        print(f"\n从 checkpoint 恢复: {pipeline_id}")
        state = checkpoint_mgr.load(pipeline_id)
        if not state:
            print(f"错误: 找不到 checkpoint {pipeline_id}")
            return
    else:
        # 创建新流水线
        config = {"yolo_mode": args.yolo, "start_stage": args.start}
        state = create_initial_state(
            pipeline_id=pipeline_id,
            date=args.date,
            config=config,
        )
        # 如果从指定 Stage 开始
        if args.start != "S1":
            state["current_stage"] = args.start

    print(f"\n启动 Pipeline: {pipeline_id}")
    print(f"日期: {args.date}")
    print(f"YOLO 模式: {args.yolo}")

    # 构建图
    graph = build_graph(
        validation_engine=validation_engine,
        stage_auditor=stage_auditor,
        total_auditor=total_auditor,
        max_retries=3,
    )

    # 执行图（recursion_limit 需覆盖完整流水线约 35 个节点）
    config = {
        "configurable": {"thread_id": pipeline_id},
        "recursion_limit": 50,
    }
    final_state = None

    print("\n开始执行...")
    for event in graph.stream(state, config):
        # LangGraph stream 返回格式: {node_name: state}
        if isinstance(event, dict) and len(event) == 1:
            node_name = list(event.keys())[0]
            node_state = event[node_name]
            final_state = node_state
            checkpoint_mgr.save(node_state)

            stage = node_state.get("current_stage")
            phase = node_state.get("current_phase")
            print(f"  [{node_name}] Stage={stage}, Phase={phase}")
        elif isinstance(event, dict) and "pipeline_id" in event:
            # 兼容直接返回 state 的格式
            final_state = event
            checkpoint_mgr.save(event)
        elif isinstance(event, tuple) and len(event) == 2:
            node_name, node_state = event
            final_state = node_state
            checkpoint_mgr.save(node_state)
            print(f"  [{node_name}] Stage={node_state.get('current_stage')}, Phase={node_state.get('current_phase')}")

    if final_state:
        print(f"\nPipeline 完成!")
        print_state(final_state)
        print_products(final_state)

        # 保存产物
        save_products(final_state)

        # Eval
        if args.eval:
            print("\n运行 Eval 评测...")
            evaluator = Evaluator()
            report = await evaluator.evaluate(final_state)
            print(f"  总分: {report.total_score:.1f}")
            print(f"  轨迹质量: {report.trajectory_quality}")
            if report.issues:
                print(f"  Issues:")
                for issue in report.issues:
                    print(f"    - {issue}")

    return final_state


def main():
    print_banner()
    args = parse_args()
    asyncio.run(run_pipeline(args))


if __name__ == "__main__":
    main()
