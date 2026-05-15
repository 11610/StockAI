"""CLI entry for the maintenance architect agent workspace."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from agent_runtime.maintenance.architect.service import (
    create_domain_agent,
    decompose_tasks,
    generate_architecture_plan,
    load_latest_architecture,
    save_architecture,
)


def run_smoke_check() -> None:
    print("[SMOKE] 导入检查通过")
    print(f"[SMOKE] generate_architecture_plan: {generate_architecture_plan is not None}")
    print(f"[SMOKE] decompose_tasks: {decompose_tasks is not None}")
    print(f"[SMOKE] create_domain_agent: {create_domain_agent is not None}")
    print(f"[SMOKE] save_architecture: {save_architecture is not None}")
    print(f"[SMOKE] load_latest_architecture: {load_latest_architecture is not None}")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="维护体系架构师")
    parser.add_argument("--smoke", action="store_true", help="仅执行快速可用性检查")
    args = parser.parse_args(argv)

    if args.smoke:
        run_smoke_check()
    else:
        print("维护体系架构师 CLI。请使用 --smoke 检查可用性，或在 VS Code 聊天中通过 maintenance-router 调用。")


if __name__ == "__main__":
    main()
