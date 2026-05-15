"""CLI entry for the maintenance code-reviewer agent workspace."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from agent_runtime.maintenance.code_reviewer.service import (
    review_architecture,
    review_code,
    save_review_report,
)


def run_smoke_check() -> None:
    print("[SMOKE] 导入检查通过")
    print(f"[SMOKE] review_architecture: {review_architecture is not None}")
    print(f"[SMOKE] review_code: {review_code is not None}")
    print(f"[SMOKE] save_review_report: {save_review_report is not None}")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="维护体系代码审核员")
    parser.add_argument("--smoke", action="store_true", help="仅执行快速可用性检查")
    args = parser.parse_args(argv)

    if args.smoke:
        run_smoke_check()
    else:
        print("维护体系代码审核员 CLI。请使用 --smoke 检查可用性，或在 VS Code 聊天中通过 maintenance-router 调用。")


if __name__ == "__main__":
    main()
