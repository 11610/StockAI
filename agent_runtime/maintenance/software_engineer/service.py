"""Maintenance software-engineer service: task implementation and assembly."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


ROOT_DIR = Path(__file__).resolve().parents[3]
PROCESS_DIR = ROOT_DIR / ".github" / "process" / "maintenance"


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def implement_task(task: Dict[str, Any], architecture_context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Implement a single small task.

    This is a scaffold function; the actual implementation is performed by the
    maintenance-software-engineer agent in VS Code chat.
    """
    return {
        "task_id": task.get("task_id", ""),
        "implemented_at": datetime.now().isoformat(),
        "status": "pending",
        "changes": [],
        "test_result": None,
    }


def run_tests(test_script_path: Optional[Path] = None) -> Dict[str, Any]:
    """Run integration tests and return results.

    If test_script_path is provided, run that script.
    Otherwise look for the latest integration test in tmp/.
    """
    if test_script_path is None:
        tmp_dir = PROCESS_DIR / "tmp"
        if tmp_dir.exists():
            candidates = sorted(tmp_dir.glob("integration-tests-*.py"))
            if candidates:
                test_script_path = candidates[-1]

    if test_script_path is None or not test_script_path.exists():
        return {"status": "no_tests", "output": "", "errors": "No test script found."}

    try:
        result = subprocess.run(
            [sys.executable, str(test_script_path)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return {
            "status": "passed" if result.returncode == 0 else "failed",
            "output": result.stdout,
            "errors": result.stderr,
            "returncode": result.returncode,
        }
    except Exception as exc:
        return {"status": "error", "output": "", "errors": str(exc)}


def assemble_final_solution(tasks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Assemble all completed small tasks into a complete solution."""
    return {
        "assembled_at": datetime.now().isoformat(),
        "task_count": len(tasks),
        "completed_count": sum(1 for t in tasks if t.get("status") == "completed"),
        "final_changes": [],
        "known_issues": [],
    }


def save_task_result(result: Dict[str, Any]) -> Path:
    _ensure_dir(PROCESS_DIR / "log")
    task_id = result.get("task_id", "unknown")
    filename = f"task-result-{task_id}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    path = PROCESS_DIR / "log" / filename
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
