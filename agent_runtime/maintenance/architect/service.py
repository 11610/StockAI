"""Maintenance architect service: plan generation and task decomposition."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


ROOT_DIR = Path(__file__).resolve().parents[3]
AGENTS_DIR = ROOT_DIR / ".github" / "agents"
PROCESS_DIR = ROOT_DIR / "data" / "maintenance"
TEMPLATE_PATH = AGENTS_DIR / "_template-domain-expert.agent.md"


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def generate_architecture_plan(requirement: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Generate an architecture plan from a maintenance requirement.

    This is a scaffold function; the actual analysis is performed by the
    maintenance-architect agent in VS Code chat. The returned dict provides
    the standard structure that downstream agents expect.
    """
    return {
        "generated_at": datetime.now().isoformat(),
        "requirement": requirement,
        "context": context or {},
        "architecture": {
            "goal": "",
            "scope": "",
            "modules": [],
            "interfaces": [],
            "data_flow": "",
            "decisions": [],
        },
        "change_list": {"create": [], "modify": [], "delete": []},
        "risks": [],
        "rollback_strategy": "",
    }


def decompose_tasks(architecture_plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Decompose an architecture plan into a list of small, testable tasks.

    Each task contains: task_id, description, scope, dependencies,
    acceptance_criteria, architecture_ref.
    """
    return []


def create_domain_agent(domain_name: str, expertise: str) -> Path:
    """Create a domain-expert agent by copying the template and filling it."""
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    agent_name = f"maintenance-domain-{domain_name}.agent.md"
    agent_path = AGENTS_DIR / agent_name

    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    filled = (
        template
        .replace("领域专家（请替换为具体领域名）", f"{domain_name}领域专家")
        .replace("name: \"领域专家（请替换为具体领域名）\"", f'name: "{domain_name}领域专家"')
        .replace("description: \"动态领域专家 Agent 模板", f'description: "{domain_name}领域专家 Agent')
        .replace("**领域范围**：[例如：数据处理管道", f"**领域范围**：{domain_name}")
        .replace("**专业知识**：[该领域的核心概念", f"**专业知识**：{expertise}")
    )

    _ensure_dir(agent_path.parent)
    agent_path.write_text(filled, encoding="utf-8")
    return agent_path


def save_architecture(plan: Dict[str, Any], name: Optional[str] = None) -> Path:
    """Save an architecture plan to the maintenance process directory."""
    _ensure_dir(PROCESS_DIR / "tmp")
    filename = f"architecture-plan-{name or datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    path = PROCESS_DIR / "tmp" / filename
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_latest_architecture() -> Optional[Dict[str, Any]]:
    """Load the most recent architecture plan from tmp/."""
    tmp_dir = PROCESS_DIR / "tmp"
    if not tmp_dir.exists():
        return None
    candidates = sorted(tmp_dir.glob("architecture-plan-*.json"))
    if not candidates:
        return None
    return json.loads(candidates[-1].read_text(encoding="utf-8"))
