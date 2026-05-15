"""CLI entry for the daily commander agent workspace."""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path
from typing import List, Optional

from agent_runtime.analysis_logging import ProcessContext
from agent_runtime.daily_commander.pipeline import build_snapshot, render_snapshot, save_snapshot
from agent_runtime.daily_commander.orchestrator import run_orchestration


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
        if out is not None:
            out.write(message + "\n")
            out.flush()
    except Exception:
        pass


def run_smoke_check() -> None:
    _safe_print("[SMOKE] 导入检查通过")
    _safe_print(f"[SMOKE] build_snapshot: {build_snapshot is not None}")
    _safe_print(f"[SMOKE] save_snapshot: {save_snapshot is not None}")


def _derive_report_paths(snapshot_path: Path) -> tuple[Path, Path]:
    html_path = snapshot_path.with_name(f"{snapshot_path.stem}-report.html")
    pdf_path = snapshot_path.with_name(f"{snapshot_path.stem}-report.pdf")
    return html_path, pdf_path


def _check_workflow_discipline(analysis_date: str) -> None:
    """工作流纪律检查：提示是否已完成调研和规划（不阻断）。"""
    from pathlib import Path
    data_dir = Path("data")
    research_file = data_dir / "progress" / f"research_{analysis_date}.json"
    plan_file = data_dir / "progress" / f"plan_{analysis_date}.md"
    if not research_file.exists():
        _safe_print("⚠️ 工作流纪律：未检测到调研产物 (data/progress/research_*.json)。建议先执行调研再启动分析。")
    if not plan_file.exists():
        _safe_print("⚠️ 工作流纪律：未检测到规划文件 (data/progress/plan_*.md)。建议先设置 Todo List。")


def run_daily_commander(save_analysis: bool = True, user_input: str = "") -> Optional[Path]:
    from datetime import date, datetime
    from analysis.trading_calendar import is_a_share_trade_day, get_previous_trade_day

    now = datetime.now()
    today = now.date()

    # === 工作流纪律检查 ===
    _check_workflow_discipline(today.isoformat())

    # === 开始前检查：确认今天是否是交易日 ===
    if not is_a_share_trade_day(today):
        prev_trade_day = get_previous_trade_day(today, include_current=False)
        if prev_trade_day is None:
            _safe_print("⚠️ 今日非交易日，且无法获取最近交易日。分析中断。")
            return None
        analysis_date = prev_trade_day.isoformat()
        _safe_print(f"⚠️ 今日 ({today}) 非交易日，自动切换至最近交易日: {analysis_date}")
    else:
        analysis_date = today.isoformat()
        _safe_print(f"✅ 今日 ({analysis_date}) 是交易日，开始分析。")

    if not save_analysis:
        _safe_print("⏭️ 跳过保存（--no-save 模式），仅完成交易日检查。")
        return None

    # === 强制模式B：通过 orchestrator 串行调度独立Agent进程 ===
    _safe_print("🚀 启动多Agent串行编排（强制模式B：Kimi CLI独立进程）...")
    success = run_orchestration(analysis_date=analysis_date, user_input=user_input)

    if not success:
        _safe_print("❌ 编排执行失败，未生成最终报告。")
        return None

    # orchestrator 实际产物路径（由 pipeline.save_snapshot 返回）
    from pathlib import Path
    output_path = Path("backtest/results/daily_analysis") / f"{analysis_date}.json"
    html_path = output_path.with_name(f"{analysis_date}-report.html")

    _safe_print(f"📊 分析完成。产物路径: {output_path}")

    _safe_print("📌 当日快照已可供后续回测修正使用。")
    return output_path if output_path.exists() else None


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="每日行情分析总指挥")
    parser.add_argument("--smoke", action="store_true", help="仅执行快速可用性检查")
    parser.add_argument("--no-save", action="store_true", help="执行分析但不保存结构化快照")
    parser.add_argument("--input", type=str, default="", help="用户输入指令（如'仅宏观'、'板块:光伏'、'个股:000001'）")
    args = parser.parse_args(argv)

    if args.smoke:
        run_smoke_check()
    else:
        run_daily_commander(save_analysis=not args.no_save, user_input=args.input)


if __name__ == "__main__":
    main()
