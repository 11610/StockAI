#!/usr/bin/env python3
"""
预测注册表管理工具

功能:
  1. 注册每日Q1-Q4的预测（append到jsonl）
  2. 查询历史预测（按日期/阶段/标的）
  3. 对比预测vs实际，计算准确率指标
  4. 输出accuracy_metrics.json供Q5使用

数据文件:
  data/prediction_registry/predictions.jsonl  (每行一条预测记录)
  data/prediction_registry/accuracy_metrics/  (按日期存放对比结果)

用法:
    # 注册Q1预测
    python tools/prediction_registry.py --register-q1 --date 2026-05-22 --product data/products/2026-05-22/Q1_product.json

    # 对比某日预测vs实际
    python tools/prediction_registry.py --compare --date 2026-05-22

    # 输出最近N日准确率趋势
    python tools/prediction_registry.py --trend --days 20
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path("D:/StockAI")
REGISTRY_DIR = PROJECT_ROOT / "data" / "prediction_registry"
PRODUCTS_DIR = PROJECT_ROOT / "data" / "products"
MARKET_DIR = PROJECT_ROOT / "data" / "market_data"

REGISTRY_FILE = REGISTRY_DIR / "predictions.jsonl"


def ensure_dir():
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    (REGISTRY_DIR / "accuracy_metrics").mkdir(parents=True, exist_ok=True)


def register_prediction(record: dict):
    ensure_dir()
    with open(REGISTRY_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"[OK] 已注册预测: {record['stage']} {record['date']}")


def register_from_product(date_str: str, stage: str):
    product_path = PRODUCTS_DIR / date_str / f"Q{stage}_product.json"
    if not product_path.exists():
        print(f"[ERROR] 产物文件不存在: {product_path}")
        return False

    data = json.loads(product_path.read_text(encoding="utf-8"))
    record = {
        "timestamp": datetime.now().isoformat(),
        "date": date_str,
        "stage": f"Q{stage}",
        "data": data,
    }
    register_prediction(record)
    return True


def load_registry() -> list[dict]:
    if not REGISTRY_FILE.exists():
        return []
    records = []
    with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def compare_predictions(date_str: str) -> dict:
    """对比某日的预测vs实际数据"""
    market_path = MARKET_DIR / f"{date_str}.json"
    if not market_path.exists():
        print(f"[ERROR] 市场数据不存在: {market_path}")
        print("请先运行: python tools/fetch_market_data.py --date {date}")
        return {}

    market = json.loads(market_path.read_text(encoding="utf-8"))
    records = [r for r in load_registry() if r["date"] == date_str]

    results = {"date": date_str, "comparisons": {}}

    for record in records:
        stage = record["stage"]
        data = record["data"]

        if stage == "Q1":
            results["comparisons"]["q1"] = compare_q1(data, market)
        elif stage == "Q2":
            results["comparisons"]["q2"] = compare_q2(data, market)
        elif stage == "Q3":
            results["comparisons"]["q3"] = compare_q3(data, market)
        elif stage == "Q4":
            results["comparisons"]["q4"] = compare_q4(data, market)

    # 保存结果
    out_path = REGISTRY_DIR / "accuracy_metrics" / f"{date_str}.json"
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 对比结果已保存: {out_path}")
    return results


def compare_q1(data: dict, market: dict) -> dict:
    """对比Q1指数预测vs实际"""
    predictions = data.get("predictions", {})
    indices = market.get("indices", {})

    comparisons = {}
    for code, pred in predictions.items():
        actual = indices.get(code, {})
        if not actual or "error" in actual:
            continue

        close = actual.get("close", 0)
        change_pct = actual.get("change_pct", 0)
        direction = "上涨" if change_pct > 0 else ("下跌" if change_pct < 0 else "震荡")

        forecast_5d = pred.get("5d", {})
        pred_direction = forecast_5d.get("direction", "")
        pred_prob_up = forecast_5d.get("prob_up", 0.5)

        # 判断方向是否正确
        direction_map = {
            "上涨": ["上涨", "震荡偏强"],
            "下跌": ["下跌", "震荡偏弱"],
            "震荡": ["震荡", "震荡偏强", "震荡偏弱"],
        }
        correct = direction in direction_map.get(pred_direction, [])

        comparisons[code] = {
            "predicted_direction": pred_direction,
            "predicted_prob_up": pred_prob_up,
            "actual_direction": direction,
            "actual_change_pct": change_pct,
            "actual_close": close,
            "direction_correct": correct,
        }

    # 计算整体准确率
    if comparisons:
        correct_count = sum(1 for c in comparisons.values() if c["direction_correct"])
        accuracy = correct_count / len(comparisons)
    else:
        accuracy = 0

    return {
        "index_comparisons": comparisons,
        "direction_accuracy": accuracy,
        "compared_count": len(comparisons),
    }


def compare_q2(data: dict, market: dict) -> dict:
    """对比Q2板块推荐vs实际表现"""
    focus_sectors = data.get("focus_sectors", [])
    sectors = market.get("sectors", {})

    sector_perf = {}
    for sector in focus_sectors:
        perf = sectors.get(sector, {})
        sector_perf[sector] = {
            "change_pct": perf.get("change_pct", 0),
            "recommended": True,
        }

    # 计算A轨胜率
    a_track = data.get("a_track", [])
    if a_track:
        a_winners = sum(1 for s in a_track if sectors.get(s, {}).get("change_pct", 0) > 0)
        a_win_rate = a_winners / len(a_track)
    else:
        a_win_rate = 0

    return {
        "sector_performances": sector_perf,
        "a_track_win_rate": a_win_rate,
    }


def compare_q3(data: dict, market: dict) -> dict:
    """对比Q3个股推荐vs实际表现"""
    stocks = data.get("recommended_stocks", [])
    market_stocks = market.get("stocks", {})

    stock_perf = {}
    for stock in stocks:
        code = stock.get("code", "")
        perf = market_stocks.get(code, {})
        stock_perf[code] = {
            "name": stock.get("name", ""),
            "track": stock.get("track", ""),
            "target_price": stock.get("target_price", 0),
            "actual_change_pct": perf.get("change_pct", 0),
            "actual_close": perf.get("close", 0),
        }

    a_track = [s for s in stocks if s.get("track") == "A轨"]
    if a_track:
        a_winners = sum(1 for s in a_track if market_stocks.get(s.get("code", ""), {}).get("change_pct", 0) > 0)
        a_win_rate = a_winners / len(a_track)
    else:
        a_win_rate = 0

    return {
        "stock_performances": stock_perf,
        "a_track_win_rate": a_win_rate,
    }


def compare_q4(data: dict, market: dict) -> dict:
    """对比Q4审核结论vs实际"""
    audit_results = data.get("audit_results", [])
    market_stocks = market.get("stocks", {})

    # 排除准确率：被排除的股票是否实际大跌
    eliminations = [a for a in audit_results if a.get("stage1_passed") == False]
    elim_correct = 0
    for elim in eliminations:
        code = elim.get("code", "")
        perf = market_stocks.get(code, {})
        if perf.get("change_pct", 0) < 0:
            elim_correct += 1

    elim_accuracy = elim_correct / len(eliminations) if eliminations else 0

    # 买入胜率：被推荐买入的股票是否实际上涨
    buys = [a for a in audit_results if a.get("decision") in ("买入", "强烈买入")]
    buy_win = 0
    for buy in buys:
        code = buy.get("code", "")
        perf = market_stocks.get(code, {})
        if perf.get("change_pct", 0) > 0:
            buy_win += 1

    buy_win_rate = buy_win / len(buys) if buys else 0

    return {
        "elimination_accuracy": elim_accuracy,
        "buy_win_rate": buy_win_rate,
        "elimination_count": len(eliminations),
        "buy_count": len(buys),
    }


def trend_analysis(days: int = 20) -> dict:
    """分析最近N日的准确率趋势"""
    metrics_dir = REGISTRY_DIR / "accuracy_metrics"
    if not metrics_dir.exists():
        return {}

    all_metrics = []
    for f in sorted(metrics_dir.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        all_metrics.append(data)

    # 取最近N日
    recent = all_metrics[-days:] if len(all_metrics) > days else all_metrics

    trend = {
        "period_days": len(recent),
        "q1_direction_accuracy": [],
        "q2_a_track_win_rate": [],
        "q3_a_track_win_rate": [],
        "q4_elimination_accuracy": [],
        "q4_buy_win_rate": [],
    }

    for m in recent:
        date = m.get("date", "")
        comps = m.get("comparisons", {})

        if "q1" in comps:
            trend["q1_direction_accuracy"].append({"date": date, "value": comps["q1"].get("direction_accuracy", 0)})
        if "q2" in comps:
            trend["q2_a_track_win_rate"].append({"date": date, "value": comps["q2"].get("a_track_win_rate", 0)})
        if "q3" in comps:
            trend["q3_a_track_win_rate"].append({"date": date, "value": comps["q3"].get("a_track_win_rate", 0)})
        if "q4" in comps:
            trend["q4_elimination_accuracy"].append({"date": date, "value": comps["q4"].get("elimination_accuracy", 0)})
            trend["q4_buy_win_rate"].append({"date": date, "value": comps["q4"].get("buy_win_rate", 0)})

    # 计算平均值
    for key in ["q1_direction_accuracy", "q2_a_track_win_rate", "q3_a_track_win_rate", "q4_elimination_accuracy", "q4_buy_win_rate"]:
        values = [v["value"] for v in trend[key]]
        trend[f"{key}_avg"] = sum(values) / len(values) if values else 0

    # 保存趋势
    out_path = REGISTRY_DIR / "trend.json"
    out_path.write_text(json.dumps(trend, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 趋势分析已保存: {out_path}")

    print(f"\n{'='*60}")
    print(f"最近{len(recent)}日准确率趋势")
    print(f"{'='*60}")
    print(f"Q1 方向准确率:     {trend.get('q1_direction_accuracy_avg', 0)*100:.1f}%")
    print(f"Q2 A轨胜率:        {trend.get('q2_a_track_win_rate_avg', 0)*100:.1f}%")
    print(f"Q3 A轨胜率:        {trend.get('q3_a_track_win_rate_avg', 0)*100:.1f}%")
    print(f"Q4 排除准确率:      {trend.get('q4_elimination_accuracy_avg', 0)*100:.1f}%")
    print(f"Q4 买入胜率:        {trend.get('q4_buy_win_rate_avg', 0)*100:.1f}%")
    print(f"{'='*60}")

    return trend


def main():
    parser = argparse.ArgumentParser(description="预测注册表管理")
    parser.add_argument("--register-q1", action="store_true", help="注册Q1预测")
    parser.add_argument("--register-q2", action="store_true", help="注册Q2预测")
    parser.add_argument("--register-q3", action="store_true", help="注册Q3预测")
    parser.add_argument("--register-q4", action="store_true", help="注册Q4预测")
    parser.add_argument("--date", required=True, help="日期 YYYY-MM-DD")
    parser.add_argument("--compare", action="store_true", help="对比预测vs实际")
    parser.add_argument("--trend", action="store_true", help="输出准确率趋势")
    parser.add_argument("--days", type=int, default=20, help="趋势分析天数")
    args = parser.parse_args()

    if args.register_q1:
        register_from_product(args.date, "1")
    if args.register_q2:
        register_from_product(args.date, "2")
    if args.register_q3:
        register_from_product(args.date, "3")
    if args.register_q4:
        register_from_product(args.date, "4")

    if args.compare:
        compare_predictions(args.date)

    if args.trend:
        trend_analysis(args.days)


if __name__ == "__main__":
    main()
