"""Thin wrapper to run each agent service with ProcessContext."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

sys.path.insert(0, ".")

from agent_runtime.analysis_logging import ProcessContext


def _load_sectors_from_product(date_str: str) -> Optional[List[str]]:
    from pathlib import Path
    p = Path(f"data/products/sector_{date_str}.json")
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        sectors = data.get("sectors", [])
        return [s["sector"] for s in sectors if "sector" in s]
    except Exception:
        return None


def _load_stocks_from_product(date_str: str) -> Optional[List[Dict[str, Any]]]:
    from pathlib import Path
    p = Path(f"data/products/stock_{date_str}.json")
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data.get("stocks", [])
    except Exception:
        return None


def _load_alpha_from_product(date_str: str) -> Optional[float]:
    from pathlib import Path
    p = Path(f"data/products/macro_{date_str}.json")
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        output = data.get("output", {})
        pos = output.get("position_coefficient")
        return float(pos) if pos is not None else None
    except Exception:
        return None


def run_macro(date_str: str) -> Dict[str, Any]:
    from agent_runtime.macro_analyst.service import build_macro_snapshot
    ctx = ProcessContext(analysis_date=date_str, task_name="macro_analyst")
    return build_macro_snapshot(context=ctx)


def run_sector(date_str: str) -> List[Dict[str, Any]]:
    from agent_runtime.sector_scout.service import scan_strong_sectors
    ctx = ProcessContext(analysis_date=date_str, task_name="sector_scout")
    return scan_strong_sectors(limit=5, macro_bias="neutral", context=ctx)


def run_stock(date_str: str) -> List[Dict[str, Any]]:
    from agent_runtime.stock_picker.service import pick_stock_candidates
    sectors = _load_sectors_from_product(date_str)
    ctx = ProcessContext(analysis_date=date_str, task_name="stock_picker")
    if not sectors:
        print("[WARN] No sector product found, using fallback sectors", file=sys.stderr)
        sectors = ["贵金属", "通信网络设备及器件", "医疗服务", "航天装备", "非银金融"]
    return pick_stock_candidates(sectors=sectors, macro_rating="中性", limit_per_track=3, context=ctx)


def run_review(date_str: str) -> Dict[str, Any]:
    from agent_runtime.stock_reviewer.service import review_candidates
    stocks = _load_stocks_from_product(date_str)
    alpha = _load_alpha_from_product(date_str)
    ctx = ProcessContext(analysis_date=date_str, task_name="stock_reviewer")
    if not stocks:
        print("[WARN] No stock product found, nothing to review", file=sys.stderr)
        return {"decisions": [], "eliminated": [], "warning": "No stock product found"}
    return review_candidates(stocks, alpha=alpha, context=ctx)


def run_feedback(date_str: str) -> Dict[str, Any]:
    from agent_runtime.backtest_feedback.service import run_feedback_loop
    return run_feedback_loop(save_today=False, evaluate_history=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run agent service wrapper")
    parser.add_argument("agent", choices=["macro", "sector", "stock", "review", "feedback"])
    parser.add_argument("--date", default="2026-05-11")
    args = parser.parse_args()

    if args.agent == "macro":
        result = run_macro(args.date)
    elif args.agent == "sector":
        result = run_sector(args.date)
    elif args.agent == "stock":
        result = run_stock(args.date)
    elif args.agent == "review":
        result = run_review(args.date)
    elif args.agent == "feedback":
        result = run_feedback(args.date)
    else:
        result = {}

    print(json.dumps(result, ensure_ascii=False, default=str))
