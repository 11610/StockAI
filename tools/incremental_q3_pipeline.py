#!/usr/bin/env python3
"""
Q3 个股深度筛选与推荐 — 增量生成流水线 (V1.0)

工作流:
  1. 11个Step分别生成，每Step生成后立即审核
  2. FAIL则仅重写该Step，已PASS的Step不受影响
  3. 全部PASS后自动合并为完整报告

用法:
    # 完整流程（从断点继续）
    python tools/incremental_q3_pipeline.py --date 2026-05-22

    # 强制重新生成某个Step
    python tools/incremental_q3_pipeline.py --date 2026-05-22 --regen-step "Step 3"

    # 仅合并已PASS的Step
    python tools/incremental_q3_pipeline.py --date 2026-05-22 --merge-only

目录结构:
    data/progress/q3/
      step0_供应链瓶颈猎手.md
      step1_技术面初筛.md
      step2_行业周期.md
      step3_财报深读.md
      step4_故事可持续性.md
      step5_利润预测.md
      step5_1_量化交易价格体系.md
      step6_基本面硬性门槛.md
      step7_综合评分与决策.md
      step8_策略总结.md
      step9_数据合规.md
      q3_status.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# ===== 配置 =====
PROJECT_ROOT = Path("D:/StockAI")
PROGRESS_DIR = PROJECT_ROOT / "data" / "progress" / "q3"
REPORT_DIR = PROJECT_ROOT / "报告"
GATE_SCRIPT = PROJECT_ROOT / "审计" / "quality_gates" / "q3_stock_gate_v2.py"

# Step列表（按生成顺序）
STEPS = [
    ('Step 0', 'Step 0: 供应链瓶颈猎手', 'step0_供应链瓶颈猎手.md'),
    ('Step 1', 'Step 1: 技术面+宏观周期初筛', 'step1_技术面初筛.md'),
    ('Step 2', 'Step 2: 行业周期阶段判断', 'step2_行业周期.md'),
    ('Step 3', 'Step 3: 财报与公告深读', 'step3_财报深读.md'),
    ('Step 4', 'Step 4: 故事可持续性检验', 'step4_故事可持续性.md'),
    ('Step 5', 'Step 5: 利润预测与目标市值', 'step5_利润预测.md'),
    ('Step 5.1', 'Step 5.1: 量化交易价格体系', 'step5_1_量化交易价格体系.md'),
    ('Step 6', 'Step 6: 基本面硬性门槛复核', 'step6_基本面硬性门槛.md'),
    ('Step 7', 'Step 7: 综合评分与决策', 'step7_综合评分与决策.md'),
    ('Step 8', 'Step 8: 策略总结与关键观察', 'step8_策略总结.md'),
    ('Step 9', 'Step 9: 数据合规声明', 'step9_数据合规声明.md'),
]


def load_status() -> dict:
    status_file = PROGRESS_DIR / "q3_status.json"
    if status_file.exists():
        return json.loads(status_file.read_text(encoding="utf-8"))
    return {}


def save_status(status: dict):
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    status_file = PROGRESS_DIR / "q3_status.json"
    status_file.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")


def run_gate(step_file: Path, step_name: str) -> dict:
    """运行对应Step的门控"""
    if not step_file.exists():
        return {"passed": False, "error": "文件不存在"}

    cmd = [sys.executable, str(GATE_SCRIPT), str(step_file), "--step", step_name]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")

    passed = result.returncode == 0
    return {
        "passed": passed,
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def print_progress(status: dict):
    """打印当前进度"""
    print("\n" + "=" * 60)
    print("Q3 增量生成流水线 — 当前进度")
    print("=" * 60)

    for step_key, step_name, _ in STEPS:
        st = status.get(step_key, {})
        state = st.get("state", "pending")
        icon = "[OK]" if state == "pass" else ("[FAIL]" if state == "fail" else "[PENDING]")
        print(f"  {icon} {step_name}")

    passed = sum(1 for step_key, _, _ in STEPS if status.get(step_key, {}).get("state") == "pass")
    total = len(STEPS)
    print(f"\n进度: {passed}/{total} Step 已PASS")
    print("=" * 60)


def merge_steps(date_str: str) -> Path | None:
    """合并所有已PASS的Step为完整报告"""
    status = load_status()

    not_passed = [name for step_key, name, _ in STEPS if status.get(step_key, {}).get("state") != "pass"]
    if not_passed:
        print("[ERROR] 以下Step未PASS，无法合并:")
        for item in not_passed:
            print(f"  - {item}")
        return None

    parts = []
    parts.append(f"# Q3 个股深度筛选与推荐 — {date_str}\n")
    parts.append("> **生成方式**: 分Step增量生成，每Step独立审核后合并\n")
    parts.append(f"> **合并时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n")

    for step_key, step_name, step_file in STEPS:
        fpath = PROGRESS_DIR / step_file
        if fpath.exists():
            content = fpath.read_text(encoding="utf-8")
            parts.append(content)
            parts.append("\n\n---\n\n")

    report_dir = REPORT_DIR / date_str
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"个股深度筛选与推荐_{date_str}.md"
    report_path.write_text("".join(parts), encoding="utf-8")

    print(f"[OK] 完整报告已合并: {report_path}")
    return report_path


def run_pipeline(date_str: str, regen_step: str | None, merge_only: bool):
    """运行完整流水线"""
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    status = load_status()

    if merge_only:
        merge_steps(date_str)
        return

    print_progress(status)

    for step_key, step_name, step_file in STEPS:
        step_path = PROGRESS_DIR / step_file

        need_gen = False
        if regen_step == step_key:
            need_gen = True
            print(f"\n[INFO] 强制重新生成: {step_name}")
        elif status.get(step_key, {}).get("state") != "pass":
            need_gen = True
            print(f"\n[INFO] {step_name} 未PASS，需要生成")

        if not need_gen:
            print(f"\n[INFO] {step_name} 已PASS，跳过")
            continue

        print(f"\n{'='*60}")
        print(f"请生成: {step_name}")
        print(f"{'='*60}")
        print(f"保存到: {step_path}")
        print(f"提示: 按模板要求生成该Step完整内容")
        print(f"\n生成完成后，按回车键继续审核...")

        if sys.stdin.isatty():
            input()
        else:
            print("[INFO] 非交互模式，假设文件已生成...")

        if not step_path.exists():
            print(f"[ERROR] 文件不存在: {step_path}")
            status[step_key] = {"state": "fail", "reason": "文件未生成", "timestamp": datetime.now().isoformat()}
            save_status(status)
            continue

        print(f"\n[INFO] 运行 {step_name} 门控...")
        result = run_gate(step_path, step_key)
        print(result.get("stdout", ""))

        status[step_key] = {
            "state": "pass" if result["passed"] else "fail",
            "timestamp": datetime.now().isoformat(),
        }
        save_status(status)
        print_progress(status)

        if not result["passed"]:
            print(f"\n[FAIL] {step_name} 未通过！请修正后重新运行")
            print(f"强制重生成: python tools/incremental_q3_pipeline.py --date {date_str} --regen-step '{step_key}'")
            return

    print("\n[OK] 所有Step已PASS！开始合并...")
    report_path = merge_steps(date_str)

    if report_path:
        print("\n[INFO] 运行完整报告门控...")
        result = subprocess.run(
            [sys.executable, str(GATE_SCRIPT), str(report_path)],
            capture_output=False, text=True, encoding="utf-8", errors="replace"
        )

    print("\n[OK] Q3增量生成流水线完成！")


def main():
    parser = argparse.ArgumentParser(description="Q3个股深度筛选增量生成流水线")
    parser.add_argument("--date", required=True, help="报告日期 (YYYY-MM-DD)")
    parser.add_argument("--regen-step", help="强制重新生成指定Step")
    parser.add_argument("--merge-only", action="store_true", help="仅合并已PASS的Step")

    args = parser.parse_args()
    run_pipeline(args.date, args.regen_step, args.merge_only)


if __name__ == "__main__":
    main()
