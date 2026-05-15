"""维护型 Agent 体系 - 本地 CLI 入口

说明：
1. VS Code 聊天 / .github/agents/maintenance-*.agent.md 才是当前主入口。
2. 本脚本只用于本地手动调试、补跑和可用性检查。
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional


def run_smoke_check() -> bool:
    """Run smoke checks for all maintenance modules."""
    modules = [
        "agent_runtime.maintenance.architect.entry",
        "agent_runtime.maintenance.test_engineer.entry",
        "agent_runtime.maintenance.software_engineer.entry",
        "agent_runtime.maintenance.code_reviewer.entry",
    ]

    all_passed = True
    for module_name in modules:
        try:
            module = __import__(module_name, fromlist=["main"])
            if hasattr(module, "run_smoke_check"):
                print(f"\n=== {module_name} ===")
                module.run_smoke_check()
            else:
                print(f"[警告] {module_name} 无 run_smoke_check 函数")
                all_passed = False
        except Exception as exc:
            print(f"[错误] {module_name} 导入失败: {exc}")
            all_passed = False

    print("\n" + "=" * 50)
    if all_passed:
        print("[SMOKE] 所有维护模块导入检查通过")
    else:
        print("[SMOKE] 部分模块检查失败")
    return all_passed


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="维护型 Agent 体系 CLI")
    parser.add_argument("--smoke", action="store_true", help="执行所有维护模块的冒烟检查")
    args = parser.parse_args(argv)

    if args.smoke:
        success = run_smoke_check()
        sys.exit(0 if success else 1)
    else:
        print("维护型 Agent 体系 CLI")
        print("=" * 50)
        print("用法:")
        print("  python run_maintenance.py --smoke    # 执行冒烟检查")
        print("")
        print("VS Code 聊天主入口: .github/agents/maintenance-router.agent.md")


if __name__ == "__main__":
    main()
