#!/usr/bin/env python3
"""
历史数据补录脚本 — 批量录入过去日期的预测到注册表

功能:
  1. 交互式录入：引导用户逐日、逐阶段输入预测数据
  2. 批量模式：从JSON文件批量导入
  3. 检测已有日期：自动跳过已存在的日期

用法:
    # 交互式补录（推荐）
    python tools/historical_backfill.py --interactive

    # 批量导入（从JSON文件）
    python tools/historical_backfill.py --import-file data/backfill_batch.json

    # 仅查看已注册日期
    python tools/historical_backfill.py --list

JSON导入文件格式:
    [
      {
        "date": "2026-05-21",
        "stage": "Q1",
        "predictions": {
          "000001": {"5d": {"direction": "震荡", "prob_up": 0.45}},
          "399006": {"5d": {"direction": "震荡偏弱", "prob_up": 0.35}}
        },
        "macro_rating": "中性",
        "position_coefficient": 0.5
      }
    ]
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path("D:/StockAI")
REGISTRY_DIR = PROJECT_ROOT / "data" / "prediction_registry"
REGISTRY_FILE = REGISTRY_DIR / "predictions.jsonl"


def ensure_dir():
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)


def load_registry() -> list[dict]:
    if not REGISTRY_FILE.exists():
        return []
    records = []
    with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return records


def get_registered_dates() -> dict[str, list[str]]:
    """获取已注册的日期和阶段"""
    records = load_registry()
    dates = {}
    for r in records:
        d = r.get("date", "")
        s = r.get("stage", "")
        if d not in dates:
            dates[d] = []
        if s not in dates[d]:
            dates[d].append(s)
    return dates


def register_prediction(record: dict):
    ensure_dir()
    with open(REGISTRY_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"[OK] 已注册: {record['stage']} {record['date']}")


def interactive_backfill():
    """交互式补录"""
    registered = get_registered_dates()

    print("=" * 60)
    print("历史预测数据补录（交互式）")
    print("=" * 60)
    print(f"\n已注册日期: {len(registered)} 个")
    for d, stages in sorted(registered.items()):
        print(f"  {d}: {', '.join(sorted(stages))}")

    print("\n输入格式: YYYY-MM-DD,Q阶段 (如: 2026-05-21,Q1)")
    print("输入 'done' 结束，输入 'skip' 跳过当前阶段\n")

    while True:
        user_input = input("日期,阶段 > ").strip()
        if user_input.lower() == "done":
            break

        parts = user_input.split(",")
        if len(parts) != 2:
            print("[ERROR] 格式错误，应为: YYYY-MM-DD,Q1")
            continue

        date_str, stage = parts[0].strip(), parts[1].strip().upper()

        # 检查是否已存在
        if date_str in registered and stage in registered[date_str]:
            print(f"[WARN] {date_str} {stage} 已存在，跳过")
            continue

        # 交互式输入数据
        print(f"\n--- 录入 {date_str} {stage} ---")

        if stage == "Q1":
            data = input_q1()
        elif stage == "Q2":
            data = input_q2()
        elif stage == "Q3":
            data = input_q3()
        elif stage == "Q4":
            data = input_q4()
        else:
            print(f"[ERROR] 未知阶段: {stage}")
            continue

        record = {
            "timestamp": datetime.now().isoformat(),
            "date": date_str,
            "stage": stage,
            "data": data,
            "source": "historical_backfill",
        }
        register_prediction(record)

        if date_str not in registered:
            registered[date_str] = []
        registered[date_str].append(stage)

    print("\n[OK] 交互式补录完成")


def input_q1() -> dict:
    """交互式输入Q1数据"""
    print("Q1 宏观方向预测录入")
    macro_rating = input("  宏观评级(强烈偏多/偏多/中性/偏空/强烈偏空) [中性]: ").strip() or "中性"
    pc = input("  仓位系数(0.0-1.0) [0.5]: ").strip() or "0.5"

    predictions = {}
    for code, name in [("000001", "上证指数"), ("399006", "创业板指"), ("000688", "科创50"), ("000300", "沪深300")]:
        direction = input(f"  {name} 5日方向预测 [震荡]: ").strip() or "震荡"
        prob = input(f"  {name} 上涨概率(0-1) [0.5]: ").strip() or "0.5"
        predictions[code] = {
            "5d": {"direction": direction, "prob_up": float(prob), "confidence": "中"}
        }

    return {
        "macro_rating": macro_rating,
        "position_coefficient": float(pc),
        "predictions": predictions,
        "gate_result": {"verdict": "PASS", "score": 0, "max_score": 0},
    }


def input_q2() -> dict:
    """交互式输入Q2数据"""
    print("Q2 板块分析录入")
    sectors_input = input("  A轨板块(逗号分隔) [半导体,AI]: ").strip() or "半导体,AI"
    a_track = [s.strip() for s in sectors_input.split(",")]

    return {
        "focus_sectors": a_track,
        "a_track": a_track,
        "sector_scores": [{"sector": s, "total_score": 0, "dimensions": {}} for s in a_track],
        "gate_result": {"verdict": "PASS", "score": 0, "max_score": 0},
    }


def input_q3() -> dict:
    """交互式输入Q3数据"""
    print("Q3 个股筛选录入")
    codes_input = input("  推荐个股代码(逗号分隔) [601138]: ").strip() or "601138"
    stocks = []
    a_track = []
    for code in codes_input.split(","):
        code = code.strip()
        name = input(f"  {code} 名称 [未知]: ").strip() or "未知"
        track = input(f"  {code} 轨道(A轨/B轨) [A轨]: ").strip() or "A轨"
        stocks.append({"code": code, "name": name, "track": track, "target_price": 0, "odds": 0})
        if track == "A轨":
            a_track.append(code)

    return {
        "recommended_stocks": stocks,
        "a_track": a_track,
        "gate_result": {"verdict": "PASS", "score": 0, "max_score": 0},
    }


def input_q4() -> dict:
    """交互式输入Q4数据"""
    print("Q4 风险审核录入")
    elim_input = input("  排除股票代码(逗号分隔，无则留空) []: ").strip()
    eliminations = [{"code": c.strip(), "stage1_passed": False} for c in elim_input.split(",") if c.strip()]

    buy_input = input("  买入推荐代码(逗号分隔，无则留空) []: ").strip()
    buys = [{"code": c.strip(), "decision": "买入"} for c in buy_input.split(",") if c.strip()]

    audit_results = eliminations + buys

    return {
        "audit_results": audit_results,
        "gate_result": {"verdict": "PASS", "score": 0, "max_score": 0},
    }


def batch_import(import_path: Path):
    """从JSON文件批量导入"""
    if not import_path.exists():
        print(f"[ERROR] 文件不存在: {import_path}")
        return

    try:
        records = json.loads(import_path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[ERROR] 解析失败: {e}")
        return

    if not isinstance(records, list):
        print("[ERROR] 导入文件应为JSON数组")
        return

    registered = get_registered_dates()
    imported = 0
    skipped = 0

    for record in records:
        date_str = record.get("date", "")
        stage = record.get("stage", "")

        if not date_str or not stage:
            print(f"[SKIP] 记录缺少date或stage: {record}")
            continue

        if date_str in registered and stage in registered[date_str]:
            print(f"[SKIP] {date_str} {stage} 已存在")
            skipped += 1
            continue

        full_record = {
            "timestamp": datetime.now().isoformat(),
            "date": date_str,
            "stage": stage,
            "data": record.get("data", record),
            "source": "historical_backfill_batch",
        }
        register_prediction(full_record)
        imported += 1

        if date_str not in registered:
            registered[date_str] = []
        registered[date_str].append(stage)

    print(f"\n[OK] 批量导入完成: 导入 {imported} 条, 跳过 {skipped} 条")


def list_registered():
    """列出已注册日期"""
    registered = get_registered_dates()
    print("=" * 60)
    print("已注册预测记录")
    print("=" * 60)
    for d in sorted(registered.keys()):
        stages = sorted(registered[d])
        print(f"  {d}: {', '.join(stages)}")
    print(f"\n总计: {len(registered)} 个日期")


def main():
    parser = argparse.ArgumentParser(description="历史预测数据补录")
    parser.add_argument("--interactive", action="store_true", help="交互式补录")
    parser.add_argument("--import-file", type=Path, help="从JSON文件批量导入")
    parser.add_argument("--list", action="store_true", help="列出已注册日期")
    args = parser.parse_args()

    if args.list:
        list_registered()
    elif args.import_file:
        batch_import(args.import_file)
    elif args.interactive:
        interactive_backfill()
    else:
        print("请指定模式: --interactive / --import-file / --list")
        print("示例:")
        print("  python tools/historical_backfill.py --interactive")
        print("  python tools/historical_backfill.py --import-file data/backfill.json")
        print("  python tools/historical_backfill.py --list")


if __name__ == "__main__":
    main()
