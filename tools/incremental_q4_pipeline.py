#!/usr/bin/env python3
"""
Q4 风险审核报告 — 增量生成流水线 (V1.0)

工作流:
  1. Tier 1 (Stage 1 硬性淘汰) 单独生成并审核
  2. 从 Tier 1 提取候选股票代码
  3. Tier 2 (Stage 2 每只股票逐一审核) 按股票单独生成并审核
  4. Tier 3 (Stage 3 五道门控 + Stage 4 Fresh Context + 审核结论) 单独生成并审核
  5. 全部PASS后自动合并为完整报告

用法:
    # 完整流程（从断点继续）
    python tools/incremental_q4_pipeline.py --date 2026-05-22

    # 强制重新生成某个Tier
    python tools/incremental_q4_pipeline.py --date 2026-05-22 --regen-tier tier1
    python tools/incremental_q4_pipeline.py --date 2026-05-22 --regen-tier tier2 --stock 601138

    # 仅合并已PASS的文件
    python tools/incremental_q4_pipeline.py --date 2026-05-22 --merge-only

目录结构:
    data/progress/q4/
      tier1_stage1.md
      tier2_601138.md
      tier2_002594.md
      ... (每只股票一个文件)
      tier3_stage34_conclusion.md
      q4_status.json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# ===== 配置 =====
PROJECT_ROOT = Path("D:/StockAI")
PROGRESS_DIR = PROJECT_ROOT / "data" / "progress" / "q4"
REPORT_DIR = PROJECT_ROOT / "报告"
GATE_SCRIPT = PROJECT_ROOT / "审计" / "quality_gates" / "q4_review_gate_v2.py"

STOCK_CODE_PATTERN = r'(?:60[01358]|00[0123]|30[013]|68[89])\d{3}'


def load_status() -> dict:
    status_file = PROGRESS_DIR / "q4_status.json"
    if status_file.exists():
        return json.loads(status_file.read_text(encoding="utf-8"))
    return {}


def save_status(status: dict):
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    status_file = PROGRESS_DIR / "q4_status.json"
    status_file.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")


def extract_codes_from_tier1(tier1_path: Path) -> list[str]:
    """从Tier 1文件中提取股票代码"""
    if not tier1_path.exists():
        return []
    text = tier1_path.read_text(encoding="utf-8")
    codes = sorted(set(re.findall(STOCK_CODE_PATTERN, text)))
    return codes


def run_gate(report_path: Path, tier: str, stock: str | None = None) -> dict:
    """运行对应Tier/Stock的门控"""
    if not report_path.exists():
        return {"passed": False, "error": "文件不存在"}

    cmd = [sys.executable, str(GATE_SCRIPT), str(report_path), "--tier", tier]
    if stock:
        cmd.extend(["--stock", stock])

    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    passed = result.returncode == 0
    return {
        "passed": passed,
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def print_progress(status: dict, codes: list[str]):
    """打印当前进度"""
    print("\n" + "=" * 60)
    print("Q4 增量生成流水线 — 当前进度")
    print("=" * 60)

    st = status.get('tier1', {})
    icon = "[OK]" if st.get("state") == "pass" else ("[FAIL]" if st.get("state") == "fail" else "[PENDING]")
    print(f"  {icon} Tier 1: Stage 1 硬性淘汰")

    for code in codes:
        st = status.get('tier2', {}).get(code, {})
        icon = "[OK]" if st.get("state") == "pass" else ("[FAIL]" if st.get("state") == "fail" else "[PENDING]")
        print(f"  {icon} Tier 2: Stage 2 股票 {code}")

    st = status.get('tier3', {})
    icon = "[OK]" if st.get("state") == "pass" else ("[FAIL]" if st.get("state") == "fail" else "[PENDING]")
    print(f"  {icon} Tier 3: Stage 3+4 审核结论")

    total = 2 + len(codes)  # tier1 + tier3 + each stock
    passed = (
        (1 if status.get('tier1', {}).get('state') == 'pass' else 0)
        + (1 if status.get('tier3', {}).get('state') == 'pass' else 0)
        + sum(1 for c in codes if status.get('tier2', {}).get(c, {}).get('state') == 'pass')
    )
    print(f"\n进度: {passed}/{total} 已PASS")
    print("=" * 60)


def merge_all(date_str: str, codes: list[str]) -> Path | None:
    """合并所有已PASS的Tier文件为完整报告"""
    status = load_status()

    # 检查所有必需文件
    missing = []
    if status.get('tier1', {}).get('state') != 'pass':
        missing.append("Tier 1")
    for code in codes:
        if status.get('tier2', {}).get(code, {}).get('state') != 'pass':
            missing.append(f"Tier 2 ({code})")
    if status.get('tier3', {}).get('state') != 'pass':
        missing.append("Tier 3")

    if missing:
        print("[ERROR] 以下部分未PASS，无法合并:")
        for item in missing:
            print(f"  - {item}")
        return None

    parts = []
    parts.append(f"# Q4 风险审核报告 — {date_str}\n")
    parts.append("> **生成方式**: 分Tier增量生成，每Tier独立审核后合并\n")
    parts.append(f"> **合并时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n")

    # Tier 1
    tier1_path = PROGRESS_DIR / "tier1_stage1.md"
    if tier1_path.exists():
        content = tier1_path.read_text(encoding="utf-8")
        # 去掉可能的前置标题，因为已经在上面添加了
        content = re.sub(r'^# .*\n', '', content)
        parts.append(content.strip())
        parts.append("\n\n---\n\n")

    # Tier 2: 每只股票
    parts.append("## Stage 2: 每只股票逐一深度风险审核\n")
    for code in codes:
        tier2_path = PROGRESS_DIR / f"tier2_{code}.md"
        if tier2_path.exists():
            content = tier2_path.read_text(encoding="utf-8")
            # 去掉可能的前置标题
            content = re.sub(r'^# .*\n', '', content)
            parts.append(content.strip())
            parts.append("\n\n")

    parts.append("---\n\n")

    # Tier 3
    tier3_path = PROGRESS_DIR / "tier3_stage34_conclusion.md"
    if tier3_path.exists():
        content = tier3_path.read_text(encoding="utf-8")
        content = re.sub(r'^# .*\n', '', content)
        parts.append(content.strip())
        parts.append("\n\n")

    report_dir = REPORT_DIR / date_str
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"风险审核_{date_str}.md"
    report_path.write_text("".join(parts), encoding="utf-8")

    print(f"[OK] 完整报告已合并: {report_path}")
    return report_path


def prompt_and_check(fpath: Path, tier: str, stock: str | None = None) -> dict:
    """提示用户生成文件，然后运行门控"""
    print(f"\n保存到: {fpath}")
    print("提示: 按模板要求生成该部分完整内容")
    print("\n生成完成后，按回车键继续审核...")

    if sys.stdin.isatty():
        input()
    else:
        print("[INFO] 非交互模式，假设文件已生成...")

    if not fpath.exists():
        print(f"[ERROR] 文件不存在: {fpath}")
        return {"passed": False, "error": "文件未生成"}

    print(f"\n[INFO] 运行 {tier} 门控...")
    result = run_gate(fpath, tier, stock)
    print(result.get("stdout", ""))
    return result


def run_pipeline(date_str: str, regen_tier: str | None, regen_stock: str | None, merge_only: bool):
    """运行完整流水线"""
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    status = load_status()

    tier1_path = PROGRESS_DIR / "tier1_stage1.md"

    if merge_only:
        codes = extract_codes_from_tier1(tier1_path)
        merge_all(date_str, codes)
        return

    # ===== Tier 1 =====
    need_gen_tier1 = regen_tier == 'tier1' or status.get('tier1', {}).get('state') != 'pass'
    if need_gen_tier1:
        print(f"\n{'='*60}")
        print("请生成: Tier 1 - Stage 1 硬性淘汰")
        print(f"{'='*60}")
        result = prompt_and_check(tier1_path, 'tier1')
        status['tier1'] = {
            "state": "pass" if result["passed"] else "fail",
            "timestamp": datetime.now().isoformat(),
        }
        save_status(status)
        if not result["passed"]:
            print("\n[FAIL] Tier 1 未通过！请修正后重新运行")
            print(f"强制重生成: python tools/incremental_q4_pipeline.py --date {date_str} --regen-tier tier1")
            return
    else:
        print("\n[INFO] Tier 1 已PASS，跳过")

    # 从Tier 1提取股票代码
    codes = extract_codes_from_tier1(tier1_path)
    if not codes:
        print("[ERROR] Tier 1 中未找到股票代码")
        return

    print(f"\n[INFO] Tier 1 提取到 {len(codes)} 只候选股票: {', '.join(codes)}")

    # ===== Tier 2: 每只股票 =====
    for code in codes:
        need_gen = regen_tier == 'tier2' and regen_stock == code
        if not need_gen and regen_tier == 'tier2' and regen_stock and regen_stock != code:
            # 强制重生成其他股票时跳过
            pass
        elif status.get('tier2', {}).get(code, {}).get('state') != 'pass':
            need_gen = True

        if not need_gen:
            print(f"\n[INFO] Tier 2 ({code}) 已PASS，跳过")
            continue

        print(f"\n{'='*60}")
        print(f"请生成: Tier 2 - Stage 2 股票 {code}")
        print(f"{'='*60}")
        tier2_path = PROGRESS_DIR / f"tier2_{code}.md"
        result = prompt_and_check(tier2_path, 'tier2', code)

        if 'tier2' not in status:
            status['tier2'] = {}
        status['tier2'][code] = {
            "state": "pass" if result["passed"] else "fail",
            "timestamp": datetime.now().isoformat(),
        }
        save_status(status)
        print_progress(status, codes)

        if not result["passed"]:
            print(f"\n[FAIL] Tier 2 ({code}) 未通过！请修正后重新运行")
            print(f"强制重生成: python tools/incremental_q4_pipeline.py --date {date_str} --regen-tier tier2 --stock {code}")
            return

    # ===== Tier 3 =====
    need_gen_tier3 = regen_tier == 'tier3' or status.get('tier3', {}).get('state') != 'pass'
    if need_gen_tier3:
        print(f"\n{'='*60}")
        print("请生成: Tier 3 - Stage 3 五道门控 + Stage 4 Fresh Context + 审核结论")
        print(f"{'='*60}")
        tier3_path = PROGRESS_DIR / "tier3_stage34_conclusion.md"
        result = prompt_and_check(tier3_path, 'tier3')
        status['tier3'] = {
            "state": "pass" if result["passed"] else "fail",
            "timestamp": datetime.now().isoformat(),
        }
        save_status(status)
        if not result["passed"]:
            print("\n[FAIL] Tier 3 未通过！请修正后重新运行")
            print(f"强制重生成: python tools/incremental_q4_pipeline.py --date {date_str} --regen-tier tier3")
            return
    else:
        print("\n[INFO] Tier 3 已PASS，跳过")

    # ===== 合并 =====
    print("\n[OK] 所有Tier已PASS！开始合并...")
    report_path = merge_all(date_str, codes)

    if report_path:
        print("\n[INFO] 运行完整报告门控...")
        subprocess.run(
            [sys.executable, str(GATE_SCRIPT), str(report_path)],
            capture_output=False, text=True, encoding="utf-8", errors="replace"
        )

    print("\n[OK] Q4增量生成流水线完成！")


def main():
    parser = argparse.ArgumentParser(description="Q4风险审核增量生成流水线")
    parser.add_argument("--date", required=True, help="报告日期 (YYYY-MM-DD)")
    parser.add_argument("--regen-tier", choices=['tier1', 'tier2', 'tier3'], help="强制重新生成指定Tier")
    parser.add_argument("--stock", help="Tier 2指定股票代码")
    parser.add_argument("--merge-only", action="store_true", help="仅合并已PASS的文件")

    args = parser.parse_args()

    if args.regen_tier == 'tier2' and not args.stock:
        print("[ERROR] --regen-tier tier2 必须搭配 --stock <code>")
        sys.exit(1)

    run_pipeline(args.date, args.regen_tier, args.stock, args.merge_only)


if __name__ == "__main__":
    main()
