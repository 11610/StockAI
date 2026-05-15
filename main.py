"""
A股 Agent 分析系统 - 可选本地 CLI 菜单

说明：
1. VS Code 聊天 / .github/agents/*.agent.md 才是当前主入口。
2. main.py 只用于本地手动调试、补跑和菜单式执行。
"""
import os
import subprocess
import sys


def run_script(script_path: str) -> bool:
    if not os.path.exists(script_path):
        print(f"[错误] 脚本不存在: {script_path}")
        return False
    try:
        result = subprocess.run([sys.executable, script_path], cwd=os.path.dirname(os.path.abspath(__file__)))
        return result.returncode == 0
    except Exception as exc:
        print(f"[错误] 运行失败: {exc}")
        return False


def print_menu() -> None:
    print("=" * 70)
    print("A股 Agent 分析系统")
    print("=" * 70)
    print("1. 运行每日行情分析总指挥（推荐）")
    print("2. 运行政策预期差回测")
    print("3. 运行回测修正Agent")
    print("0. 退出")


def main() -> None:
    while True:
        print_menu()
        choice = input("请输入选项 (0-3): ").strip()

        if choice == "0":
            print("退出。")
            break
        elif choice == "1":
            run_script("run_daily_commander.py")
        elif choice == "2":
            run_script("backtest/backtest_policy_expectation.py")
        elif choice == "3":
            run_script("run_backtest_feedback_agent.py")
        else:
            print("无效选项，请重新输入。")

        print("-" * 70)
        input("按回车继续...")


if __name__ == "__main__":
    main()
