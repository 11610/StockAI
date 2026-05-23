#!/usr/bin/env python3
"""
Q2 板块五维评分与持续性评估 — 增量生成流水线 (V1.0)

工作流:
  1. 7个独立章节分别生成，每章生成后立即审核
  2. 第四章的每个二级子章节分别生成（每个候选板块5个子章节）
  3. FAIL则仅重写该章节，已PASS的章节不受影响
  4. 全部PASS后自动合并为完整报告

用法:
    # 完整流程（从断点继续）
    python tools/incremental_q2_pipeline.py --date 2026-05-22 --candidates "半导体,PCB"

    # 强制重新生成某个章节
    python tools/incremental_q2_pipeline.py --date 2026-05-22 --candidates "半导体,PCB" --regen-chapter ch3

    # 仅合并已PASS的章节
    python tools/incremental_q2_pipeline.py --date 2026-05-22 --candidates "半导体,PCB" --merge-only

目录结构:
    data/progress/q2/
      ch1_宏观背景.md
      ch2_市场全景.md
      ch3_五维评分.md
      ch5_排除板块.md
      ch6_策略建议.md
      ch7_数据合规.md
      ch8_总结.md
      ch4_{板块名}_数据快照.md
      ch4_{板块名}_五维拆解.md
      ch4_{板块名}_理论融合.md
      ch4_{板块名}_持续性.md
      ch4_{板块名}_供应链.md
      q2_status.json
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
PROGRESS_DIR = PROJECT_ROOT / "data" / "progress" / "q2"
REPORT_DIR = PROJECT_ROOT / "报告"
GATE_SCRIPT = PROJECT_ROOT / "审计" / "quality_gates" / "q2_sector_gate.py"

# 独立章节（按生成顺序）
INDEPENDENT_CHAPTERS = [
    ('ch1', '一、宏观背景定位', 'ch1_宏观背景.md'),
    ('ch2', '二、市场全景扫描', 'ch2_市场全景.md'),
    ('ch3', '三、五维评分详表', 'ch3_五维评分.md'),
    ('ch5', '五、排除板块简析', 'ch5_排除板块.md'),
    ('ch6', '六、候选排序与策略建议', 'ch6_策略建议.md'),
    ('ch7', '七、数据合规声明', 'ch7_数据合规.md'),
    ('ch8', '八、总结', 'ch8_总结.md'),
]

# 第四章子章节（每个候选板块）
CH4_SUBCHAPTERS = [
    ('ch4_data', '数据快照'),
    ('ch4_five', '五维评分拆解'),
    ('ch4_theory', '五套理论融合走势判断'),
    ('ch4_sustain', '持续性评估'),
    ('ch4_supply', '供应链瓶颈猎手方法论'),
]


def load_status() -> dict:
    status_file = PROGRESS_DIR / "q2_status.json"
    if status_file.exists():
        return json.loads(status_file.read_text(encoding="utf-8"))
    return {}


def save_status(status: dict):
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    status_file = PROGRESS_DIR / "q2_status.json"
    status_file.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")


def run_gate(chapter_file: Path, chapter_key: str | None = None) -> dict:
    """运行门控"""
    if not chapter_file.exists():
        return {"passed": False, "error": "文件不存在"}

    cmd = [sys.executable, str(GATE_SCRIPT), str(chapter_file)]
    if chapter_key:
        cmd.extend(["--chapter", chapter_key])

    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")

    # 解析输出
    passed = result.returncode == 0
    return {
        "passed": passed,
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def print_progress(status: dict, candidates: list[str]):
    """打印当前进度"""
    print("\n" + "=" * 60)
    print("Q2 增量生成流水线 — 当前进度")
    print("=" * 60)

    # 独立章节
    print("\n[独立章节]")
    for ch_key, ch_name, _ in INDEPENDENT_CHAPTERS:
        st = status.get(ch_key, {})
        state = st.get("state", "pending")
        icon = "[OK]" if state == "pass" else ("[FAIL]" if state == "fail" else "[PENDING]")
        print(f"  {icon} {ch_name}")

    # 第四章子章节
    print("\n[第四章 - 候选板块深度分析]")
    for candidate in candidates:
        print(f"  板块: {candidate}")
        for ch4_key, ch4_name in CH4_SUBCHAPTERS:
            key = f"{ch4_key}_{candidate}"
            st = status.get(key, {})
            state = st.get("state", "pending")
            icon = "[OK]" if state == "pass" else ("[FAIL]" if state == "fail" else "[PENDING]")
            print(f"    {icon} {ch4_name}")

    # 统计
    total = len(INDEPENDENT_CHAPTERS) + len(candidates) * len(CH4_SUBCHAPTERS)
    passed = sum(1 for ch_key, _, _ in INDEPENDENT_CHAPTERS if status.get(ch_key, {}).get("state") == "pass")
    for candidate in candidates:
        for ch4_key, _ in CH4_SUBCHAPTERS:
            key = f"{ch4_key}_{candidate}"
            if status.get(key, {}).get("state") == "pass":
                passed += 1

    print(f"\n进度: {passed}/{total} 章节已PASS")
    print("=" * 60)


def merge_chapters(date_str: str, candidates: list[str]) -> Path | None:
    """合并所有已PASS的章节为完整报告"""
    status = load_status()

    # 检查所有章节是否PASS
    not_passed = []
    for ch_key, ch_name, _ in INDEPENDENT_CHAPTERS:
        if status.get(ch_key, {}).get("state") != "pass":
            not_passed.append(ch_name)
    for candidate in candidates:
        for ch4_key, ch4_name in CH4_SUBCHAPTERS:
            key = f"{ch4_key}_{candidate}"
            if status.get(key, {}).get("state") != "pass":
                not_passed.append(f"{candidate} - {ch4_name}")

    if not_passed:
        print(f"[ERROR] 以下章节未PASS，无法合并:")
        for item in not_passed:
            print(f"  - {item}")
        return None

    # 合并
    parts = []
    parts.append(f"# Q2 板块五维评分与持续性评估 — {date_str}\n")
    parts.append("> **生成方式**: 分章节增量生成，每章独立审核后合并\n")
    parts.append(f"> **合并时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
    parts.append(f"> **候选板块**: {', '.join(candidates)}\n\n")

    # 独立章节
    for ch_key, ch_name, ch_file in INDEPENDENT_CHAPTERS:
        fpath = PROGRESS_DIR / ch_file
        if fpath.exists():
            parts.append(fpath.read_text(encoding="utf-8"))
            parts.append("\n\n")

    # 第四章：候选板块深度分析
    parts.append("## 四、候选板块深度分析\n\n")
    for candidate in candidates:
        parts.append(f"### {candidate}\n\n")
        for ch4_key, ch4_name in CH4_SUBCHAPTERS:
            fpath = PROGRESS_DIR / f"ch4_{candidate}_{ch4_key}.md"
            if fpath.exists():
                content = fpath.read_text(encoding="utf-8")
                parts.append(f"#### {ch4_name}\n\n")
                parts.append(content)
                parts.append("\n\n")

    # 写入
    report_dir = REPORT_DIR / date_str
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"板块分析_{date_str.replace('-', '')}_五维评分.md"
    report_path.write_text("".join(parts), encoding="utf-8")

    print(f"[OK] 完整报告已合并: {report_path}")
    return report_path


def run_pipeline(date_str: str, candidates: list[str], regen_chapter: str | None, merge_only: bool):
    """运行完整流水线"""
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    status = load_status()

    if merge_only:
        merge_chapters(date_str, candidates)
        return

    print_progress(status, candidates)

    # === 第一阶段：独立章节 ===
    for ch_key, ch_name, ch_file in INDEPENDENT_CHAPTERS:
        ch_path = PROGRESS_DIR / ch_file

        need_gen = False
        if regen_chapter == ch_key:
            need_gen = True
            print(f"\n[INFO] 强制重新生成: {ch_name}")
        elif status.get(ch_key, {}).get("state") != "pass":
            need_gen = True
            print(f"\n[INFO] {ch_name} 未PASS，需要生成")

        if not need_gen:
            print(f"\n[INFO] {ch_name} 已PASS，跳过")
            continue

        print(f"\n{'='*60}")
        print(f"请生成: {ch_name}")
        print(f"{'='*60}")
        print(f"保存到: {ch_path}")
        print(f"提示: 按模板要求生成该章节完整内容")
        print(f"\n生成完成后，按回车键继续审核...")

        if sys.stdin.isatty():
            input()
        else:
            print("[INFO] 非交互模式，假设文件已生成...")

        if not ch_path.exists():
            print(f"[ERROR] 文件不存在: {ch_path}")
            status[ch_key] = {"state": "fail", "reason": "文件未生成", "timestamp": datetime.now().isoformat()}
            save_status(status)
            continue

        print(f"\n[INFO] 运行 {ch_name} 门控...")
        result = run_gate(ch_path, ch_key)
        print(result.get("stdout", ""))

        status[ch_key] = {
            "state": "pass" if result["passed"] else "fail",
            "timestamp": datetime.now().isoformat(),
        }
        save_status(status)
        print_progress(status, candidates)

        if not result["passed"]:
            print(f"\n[FAIL] {ch_name} 未通过！请修正后重新运行")
            return

    # === 第二阶段：第四章子章节 ===
    print(f"\n{'='*60}")
    print("进入第四章：候选板块深度分析")
    print(f"{'='*60}")

    for candidate in candidates:
        print(f"\n--- 板块: {candidate} ---")
        for ch4_key, ch4_name in CH4_SUBCHAPTERS:
            ch4_file = f"ch4_{candidate}_{ch4_key}.md"
            ch4_path = PROGRESS_DIR / ch4_file
            status_key = f"{ch4_key}_{candidate}"

            need_gen = False
            if regen_chapter == status_key:
                need_gen = True
                print(f"\n[INFO] 强制重新生成: {candidate} - {ch4_name}")
            elif status.get(status_key, {}).get("state") != "pass":
                need_gen = True
                print(f"\n[INFO] {candidate} - {ch4_name} 未PASS，需要生成")

            if not need_gen:
                print(f"  [OK] {ch4_name} 已PASS")
                continue

            print(f"\n{'='*60}")
            print(f"请生成: {candidate} - {ch4_name}")
            print(f"{'='*60}")
            print(f"保存到: {ch4_path}")
            print(f"提示: 按模板 {ch4_name} 要求生成")
            print(f"\n生成完成后，按回车键继续审核...")

            if sys.stdin.isatty():
                input()
            else:
                print("[INFO] 非交互模式，假设文件已生成...")

            if not ch4_path.exists():
                print(f"[ERROR] 文件不存在: {ch4_path}")
                status[status_key] = {"state": "fail", "reason": "文件未生成", "timestamp": datetime.now().isoformat()}
                save_status(status)
                continue

            print(f"\n[INFO] 运行 {candidate} - {ch4_name} 门控...")
            result = run_gate(ch4_path, ch4_key)
            print(result.get("stdout", ""))

            status[status_key] = {
                "state": "pass" if result["passed"] else "fail",
                "timestamp": datetime.now().isoformat(),
            }
            save_status(status)

            if not result["passed"]:
                print(f"\n[FAIL] {candidate} - {ch4_name} 未通过！请修正后重新运行")
                print(f"强制重生成: python tools/incremental_q2_pipeline.py --date {date_str} --candidates '{','.join(candidates)}' --regen-chapter {status_key}")
                return

    # === 第三阶段：合并 ===
    print("\n[OK] 所有章节已PASS！开始合并...")
    report_path = merge_chapters(date_str, candidates)

    if report_path:
        print("\n[INFO] 运行完整报告门控...")
        result = run_gate(report_path)
        print(result.get("stdout", ""))

    print("\n[OK] Q2增量生成流水线完成！")


def main():
    parser = argparse.ArgumentParser(description="Q2板块分析增量生成流水线")
    parser.add_argument("--date", required=True, help="报告日期 (YYYY-MM-DD)")
    parser.add_argument("--candidates", required=True, help="候选板块，逗号分隔（如: 半导体,PCB）")
    parser.add_argument("--regen-chapter", help="强制重新生成指定章节")
    parser.add_argument("--merge-only", action="store_true", help="仅合并已PASS的章节")

    args = parser.parse_args()
    candidates = [c.strip() for c in args.candidates.split(",")]

    if len(candidates) < 2:
        print("[ERROR] 至少需要2个候选板块")
        sys.exit(1)

    run_pipeline(args.date, candidates, args.regen_chapter, args.merge_only)


if __name__ == "__main__":
    main()
