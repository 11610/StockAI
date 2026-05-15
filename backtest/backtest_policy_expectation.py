"""
政策预期差事件研究与回测校验脚本。

定位：
1. 用于验证政策事件抽取是否具备研究价值，并生成事件研究结果表。
2. 用于给 policy_expectation 模块做 sanity check，而不是每日 live 分析必跑链路。

输出结果：
1. 政策事件明细（含量化利率 + 语义事件）
2. 事件研究汇总（按来源/方向分组，统计未来收益）
3. 可接入择时系统的日度政策信号
4. 基于政策信号的最简指数择时对照
5. 政治局/国常会专项语义事件表（超预期分级）
"""
from __future__ import annotations

from pathlib import Path
import sys

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.policy_expectation import (
    attach_forward_returns,
    build_daily_policy_signal,
    classify_policy_surprise,
    fetch_policy_events,
    get_politburo_meeting_events,
    load_shanghai_index,
    save_manual_event_template,
    summarize_event_study,
)


OUTPUT_DIR = Path(__file__).resolve().parent / "results"


def run_policy_signal_strategy(index_df: pd.DataFrame, signal_df: pd.DataFrame) -> pd.DataFrame:
    """基于政策信号做一个最简择时对照，验证可接策略化。"""
    merged = index_df[["date", "close"]].merge(
        signal_df[["date", "policy_signal", "policy_bias"]],
        on="date",
        how="left",
    )
    merged["policy_signal"] = merged["policy_signal"].fillna(0.0)
    merged["daily_return"] = merged["close"].pct_change().fillna(0.0)
    merged["position"] = (merged["policy_signal"].shift(1).fillna(0.0) > 0).astype(int)
    merged["strategy_return"] = merged["position"] * merged["daily_return"]
    merged["buy_hold_curve"] = (1 + merged["daily_return"]).cumprod()
    merged["strategy_curve"] = (1 + merged["strategy_return"]).cumprod()
    return merged


def summarize_strategy(strategy_df: pd.DataFrame) -> pd.DataFrame:
    """输出简单策略与买入持有的对照指标。"""
    if strategy_df.empty:
        return pd.DataFrame()

    def max_drawdown(curve: pd.Series) -> float:
        rolling_max = curve.cummax()
        drawdown = curve / rolling_max - 1
        return float(drawdown.min())

    total_days = max(len(strategy_df), 1)
    annual_factor = 252 / total_days
    strategy_total = strategy_df["strategy_curve"].iloc[-1] - 1
    buy_hold_total = strategy_df["buy_hold_curve"].iloc[-1] - 1

    summary = pd.DataFrame(
        [
            {
                "strategy": "policy_signal_timing",
                "total_return": strategy_total,
                "annualized_return": (1 + strategy_total) ** annual_factor - 1,
                "max_drawdown": max_drawdown(strategy_df["strategy_curve"]),
                "trading_days_in_position": int(strategy_df["position"].sum()),
                "position_ratio": strategy_df["position"].mean(),
            },
            {
                "strategy": "buy_and_hold",
                "total_return": buy_hold_total,
                "annualized_return": (1 + buy_hold_total) ** annual_factor - 1,
                "max_drawdown": max_drawdown(strategy_df["buy_hold_curve"]),
                "trading_days_in_position": len(strategy_df),
                "position_ratio": 1.0,
            },
        ]
    )
    return summary


def run_policy_backtest(start_date: str = "2010-01-01") -> dict[str, Path]:
    index_df = load_shanghai_index(start_date=start_date)
    events_df = fetch_policy_events(start_date=start_date, include_manual=False, include_official_semantic=True)

    if events_df.empty:
        raise RuntimeError("未获取到政策事件，请检查 AkShare 环境或补充 data/policy_events_manual.csv")

    events_with_returns = attach_forward_returns(events_df, index_df)
    event_summary = summarize_event_study(events_with_returns)
    daily_signal = build_daily_policy_signal(index_df, events_df)
    strategy_curve = run_policy_signal_strategy(index_df, daily_signal)
    strategy_summary = summarize_strategy(strategy_curve)

    # 语义事件专项：政治局/国常会/两会分级
    events_classified = classify_policy_surprise(events_df)
    politburo_events = get_politburo_meeting_events(events_classified)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_paths = {
        "events": OUTPUT_DIR / "policy_events.csv",
        "event_study": OUTPUT_DIR / "policy_event_study_summary.csv",
        "daily_signal": OUTPUT_DIR / "policy_daily_signal.csv",
        "strategy_curve": OUTPUT_DIR / "policy_signal_strategy_curve.csv",
        "strategy_summary": OUTPUT_DIR / "policy_signal_strategy_summary.csv",
        "semantic_events": OUTPUT_DIR / "policy_semantic_politburo.csv",
    }

    events_with_returns.to_csv(output_paths["events"], index=False, encoding="utf-8-sig")
    event_summary.to_csv(output_paths["event_study"], index=False, encoding="utf-8-sig")
    daily_signal.to_csv(output_paths["daily_signal"], index=False, encoding="utf-8-sig")
    strategy_curve.to_csv(output_paths["strategy_curve"], index=False, encoding="utf-8-sig")
    strategy_summary.to_csv(output_paths["strategy_summary"], index=False, encoding="utf-8-sig")
    politburo_events.to_csv(output_paths["semantic_events"], index=False, encoding="utf-8-sig")

    manual_template = save_manual_event_template()

    print("=" * 70)
    print("政策预期差回测完成")
    print("=" * 70)
    print(f"全部事件数量: {len(events_with_returns)}")
    print(f"语义事件（政治局/国常会/两会）: {len(politburo_events)}")
    print(f"事件研究汇总: {output_paths['event_study']}")
    print(f"日度政策信号: {output_paths['daily_signal']}")
    print(f"策略对照: {output_paths['strategy_summary']}")
    print(f"语义事件专项: {output_paths['semantic_events']}")
    print(f"手工事件模板（可补充新事件）: {manual_template}")

    if not politburo_events.empty:
        cols = ["event_date", "source_name", "surprise_tier", "weighted_score", "description"]
        display_cols = [c for c in cols if c in politburo_events.columns]
        print("\n政治局/国常会语义事件预期差分级:")
        print(politburo_events[display_cols].to_string(index=False))

    if not event_summary.empty:
        print("\n事件研究摘要:")
        print(event_summary.to_string(index=False))

    if not strategy_summary.empty:
        print("\n策略摘要:")
        print(strategy_summary.to_string(index=False))

    return output_paths


if __name__ == "__main__":
    run_policy_backtest()