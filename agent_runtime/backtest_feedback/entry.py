"""CLI entry for the backtest feedback agent workspace."""

from __future__ import annotations

import argparse
import io
import sys
from typing import Iterable, List, Optional, Tuple

from agent_runtime.backtest_feedback.service import run_feedback_loop
from agent_runtime.analysis_logging import ProcessContext


if getattr(sys.stdout, "closed", False):
    sys.stdout = sys.__stdout__
try:
    if hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass



def _safe_print(*args: object) -> None:
    try:
        message = " ".join(str(arg) for arg in args)
        out = getattr(sys, "__stdout__", None)
        if out is None or getattr(out, "closed", False):
            out = getattr(sys, "__stderr__", None)
        if out is not None and not getattr(out, "closed", False):
            out.write(message + "\n")
            out.flush()
    except Exception:
        pass



def _parse_windows(raw: str) -> Tuple[int, ...]:
    windows = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        windows.append(int(item))
    return tuple(windows)



def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="每日分析回测修正 Agent")
    parser.add_argument("--save-only", action="store_true", help="仅保存今日分析快照")
    parser.add_argument("--evaluate-only", action="store_true", help="仅回测历史快照")
    parser.add_argument("--limit", type=int, default=None, help="限制回测的历史快照数量")
    parser.add_argument("--lookahead", default="", help="可选观察窗口，逗号分隔，例如 1,3,5,10；留空则仅运行每日状态机跟踪")
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if any(arg in ("-h", "--help") for arg in raw_args):
        _safe_print(parser.format_help().rstrip())
        return

    args = parser.parse_args(raw_args)

    save_today = not args.evaluate_only
    evaluate_history = not args.save_only

    from datetime import date
    analysis_date = date.today().isoformat()
    context = ProcessContext(analysis_date=analysis_date, task_name="backtest_feedback")

    result = run_feedback_loop(
        save_today=save_today,
        evaluate_history=evaluate_history,
        limit=args.limit,
        lookahead_windows=_parse_windows(args.lookahead),
        context=context,
    )

    _safe_print("=" * 80)
    _safe_print("每日分析回测修正 Agent")
    _safe_print("=" * 80)

    if result.get("snapshot_path"):
        _safe_print(f"今日分析快照: {result['snapshot_path']}")

    summary = result.get("summary")
    if summary:
        _safe_print(f"已评估快照数: {summary.get('evaluable_snapshots')} / {summary.get('total_snapshots')}")
        for window in summary.get("windows", []):
            window_key = str(window)
            _safe_print(
                f"{window_key}日方向命中率: {summary.get('market_bias_accuracy', {}).get(window_key)}  "
                f"逐票推荐命中率: {summary.get('recommendation_accuracy', {}).get(window_key)}"
            )
        _safe_print(
            f"终态逐票命中率: {summary.get('recommendation_terminal_hit_rate')}  "
            f"样本数: {summary.get('recommendation_terminal_sample_count')}"
        )
        _safe_print(f"系统统一跟踪上限: {summary.get('tracking_timeout_trade_days')} 个交易日")
        _safe_print(f"反馈摘要: {result.get('summary_path')}")
        _safe_print(f"修正配置: {result.get('adjustments_path')}")
        _safe_print(f"推荐跟踪: {result.get('tracking_path')}")
        _safe_print(f"失败归因: {result.get('failures_path')}")
        for note in summary.get("recommendations", []):
            _safe_print(f"- {note}")


if __name__ == "__main__":
    main()
