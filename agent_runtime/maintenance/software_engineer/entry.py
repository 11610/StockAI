"""CLI entry for the maintenance software-engineer agent workspace."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from agent_runtime.maintenance.software_engineer.service import (
    assemble_final_solution,
    implement_task,
    run_tests,
    save_task_result,
)


def run_smoke_check() -> None:
    print("[SMOKE] 导入检查通过")
    print(f"[SMOKE] implement_task: {implement_task is not None}")
    print(f"[SMOKE] run_tests: {run_tests is not None}")
    print(f"[SMOKE] assemble_final_solution: {assemble_final_solution is not None}")
    print(f"[SMOKE] save_task_result: {save_task_result is not None}")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="维护体系软件工程师")
    parser.add_argument("--smoke", action="store_true", help="仅执行快速可用性检查")
    args = parser.parse_args(argv)

    if args.smoke:
        run_smoke_check()
    else:
        print("维护体系软件工程师 CLI。请使用 --smoke 检查可用性，或在 VS Code 聊天中通过 maintenance-router 调用。")


if __name__ == "__main__":
    main()
