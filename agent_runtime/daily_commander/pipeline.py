"""Daily commander pipeline wrappers for agent-facing reads and execution."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent_runtime.analysis_logging import ProcessContext, ProcessComplianceError
from analysis.daily_analysis_pipeline import (
    build_daily_analysis_snapshot as _build_daily_analysis_snapshot,
    load_daily_analysis_snapshots as _load_daily_analysis_snapshots,
    load_feedback_adjustments as _load_feedback_adjustments,
    render_snapshot_lines as _render_snapshot_lines,
    save_daily_analysis_snapshot as _save_daily_analysis_snapshot,
)


def build_snapshot(now: Optional[datetime] = None, context: Optional[ProcessContext] = None) -> Dict[str, Any]:
    if context is None:
        raise ProcessComplianceError(
            "build_snapshot 必须传入 ProcessContext。"
            "总指挥在调用前必须先创建 ProcessContext(analysis_date=..., task_name='daily_commander')。"
        )
    snapshot = _build_daily_analysis_snapshot(now=now)
    # 总指挥也必须将快照摘要写入 tmp/
    import json as _json
    context.write_tmp(
        f"snapshot_raw_{context.analysis_date}.json",
        _json.dumps(snapshot, ensure_ascii=False, default=str),
    )
    return snapshot


def render_snapshot(snapshot: Dict[str, Any]) -> List[str]:
    return list(_render_snapshot_lines(snapshot))


def save_snapshot(snapshot: Dict[str, Any], context: Optional[ProcessContext] = None) -> Path:
    if context is None:
        raise ProcessComplianceError(
            "save_snapshot 必须传入 ProcessContext。"
            "日报落盘前必须先创建 ProcessContext 并完成过程文件写入。"
        )
    path = _save_daily_analysis_snapshot(snapshot)
    # 落盘后更新 current.md 索引
    context.write_tmp(
        f"snapshot_saved_{context.analysis_date}.md",
        f"- 分析快照已保存: {path}\n- HTML/PDF 日报已导出\n",
    )
    # 注意：finalize() 由调用方（如 run_report_stage）负责，不在此处调用
    return path


def load_snapshots(limit: Optional[int] = None) -> List[Dict[str, Any]]:
    return _load_daily_analysis_snapshots(limit=limit)


def load_feedback_config() -> Dict[str, Any]:
    return _load_feedback_adjustments()
