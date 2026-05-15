"""CLI entry for the maintenance test-engineer agent workspace."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from agent_runtime.maintenance.test_engineer.service import (
    generate_integration_tests,
    generate_test_plan,
    save_integration_tests,
    save_test_plan,
)


def run_smoke_check() -> None:
    print("[SMOKE] 导入检查通过")
    print(f"[SMOKE] generate_test_plan: {generate_test_plan is not None}")
    print(f"[SMOKE] generate_integration_tests: {generate_integration_tests is not None}")
    print(f"[SMOKE] save_test_plan: {save_test_plan is not None}")
    print(f"[SMOKE] save_integration_tests: {save_integration_tests is not None}")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="维护体系测试工程师")
    parser.add_argument("--smoke", action="store_true", help="仅执行快速可用性检查")
    args = parser.parse_args(argv)

    if args.smoke:
        run_smoke_check()
    else:
        print("维护体系测试工程师 CLI。请使用 --smoke 检查可用性，或在 VS Code 聊天中通过 maintenance-router 调用。")


if __name__ == "__main__":
    main()
