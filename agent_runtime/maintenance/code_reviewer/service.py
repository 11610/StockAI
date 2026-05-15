"""Maintenance code-reviewer service: positive and negative review reports."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


ROOT_DIR = Path(__file__).resolve().parents[3]
PROCESS_DIR = ROOT_DIR / ".github" / "process" / "maintenance"


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def review_architecture(architecture_plan: Dict[str, Any]) -> Dict[str, Any]:
    """Review an architecture plan with positive and negative checks.

    This is a scaffold function; the actual review is performed by the
    maintenance-code-reviewer agent in VS Code chat.
    """
    return {
        "reviewed_at": datetime.now().isoformat(),
        "target": "architecture",
        "positive": {"completeness": "", "best_practices": "", "consistency": "", "maintainability": ""},
        "negative": {"risks": [], "edge_cases": [], "conflicts": [], "over_engineering": [], "security": []},
        "conclusion": "pending",
        "key_issues": [],
        "recommendations": [],
        "disputes": [],
    }


def review_code(code_changes: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Review code changes with positive and negative checks."""
    return {
        "reviewed_at": datetime.now().isoformat(),
        "target": "code",
        "positive": {"completeness": "", "best_practices": "", "consistency": "", "maintainability": ""},
        "negative": {"risks": [], "edge_cases": [], "conflicts": [], "over_engineering": [], "security": []},
        "conclusion": "pending",
        "key_issues": [],
        "recommendations": [],
        "disputes": [],
    }


def save_review_report(report: Dict[str, Any], name: Optional[str] = None) -> Path:
    _ensure_dir(PROCESS_DIR / "summary")
    target = report.get("target", "unknown")
    filename = f"review-report-{target}-{name or datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    path = PROCESS_DIR / "summary" / filename
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
