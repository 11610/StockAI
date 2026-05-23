#!/usr/bin/env python3
"""
Q5 回测验证 — 增量生成流水线 (V1.0)

工作流:
  1. 分Tier生成，每Tier生成后立即审核
  2. FAIL则要求重新生成该Tier
  3. 全部PASS后自动合并为完整报告
  4. 自动运行 extract_outputs.py 生成 Q5_product.json

用法:
    # 完整流程
    python tools/incremental_q5_pipeline.py --date 2026-05-22

    # 强制重新生成某个Tier
    python tools/incremental_q5_pipeline.py --date 2026-05-22 --regen-tier 3

    # 仅合并已PASS的Tier
    python tools/incremental_q5_pipeline.py --date 2026-05-22 --merge-only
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
PROGRESS_DIR = PROJECT_ROOT / "data" / "progress"
REPORT_DIR = PROJECT_ROOT / "报告"
GATE_SCRIPT = PROJECT_ROOT / "审计" / "quality_gates" / "q5_backtest_gate_v2.py"
EXTRACT_SCRIPT = PROJECT_ROOT / "tools" / "extract_outputs.py"

TIER_CONFIG = {
    1: {
        "name": "Tier 1: 当日全链条结果回顾",
        "file": "q5_tier1.md",
        "description": "Q1-Q4结果摘要 + 当日最终操作建议",
    },
    2: {
        "name": "Tier 2: 历史修正建议实施状态追踪",
        "file": "q5_tier2.md",
        "description": "历史Q5修正追踪表 + 延期修正升级判断",
    },
    3: {
        "name": "Tier 3: 新增系统性偏差",
        "file": "q5_tier3.md",
        "description": "偏差现象 + 根因分析 + 偏差性质判定",
    },
    4: {
        "name": "Tier 4: 修正优化",
        "file": "q5_tier4.md",
        "description": "修正建议总览 + JSON详细修正 + 最小证伪条件 + 实施路径",
    },
    5: {
        "name": "Tier 5: 合格判断",
        "file": "q5_tier5.md",
        "description": "各模块评估 + 关键判断",
    },
    6: {
        "name": "Tier 6: 当日推荐特别风险提示",
        "file": "q5_tier6.md",
        "description": "事后审视每只推荐股",
    },
    7: {
        "name": "Tier 7: 数据溯源与局限性声明",
        "file": "q5_tier7.md",
        "description": "数据溯源 + 原则遵守声明",
    },
    8: {
        "name": "Tier 8: 待用户确认事项",
        "file": "q5_tier8.md",
        "description": "待确认事项表 + 确认方式说明",
    },
    9: {
        "name": "Tier 9: 关键事件日历",
        "file": "q5_tier9.md",
        "description": "未来关键事件",
    },
}


def load_status() -> dict:
    status_file = PROGRESS_DIR / "q5_status.json"
    if status_file.exists():
        return json.loads(status_file.read_text(encoding="utf-8"))
    return {str(t): {"state": "pending", "score": 0, "max_score": 0, "timestamp": ""} for t in TIER_CONFIG}


def save_status(status: dict):
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    status_file = PROGRESS_DIR / "q5_status.json"
    status_file.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")


def run_gate(tier: int, tier_file: Path) -> dict:
    if not GATE_SCRIPT.exists():
        print(f"[ERROR] 门控脚本不存在: {GATE_SCRIPT}")
        return {"passed": False, "error": "门控脚本不存在"}

    cmd = [sys.executable, str(GATE_SCRIPT), str(tier_file)]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    return {"passed": result.returncode == 0, "output": result.stdout}


def print_progress(status: dict):
    print("\n" + "=" * 60)
    print("Q5 增量生成流水线 — 当前进度")
    print("=" * 60)
    for tier in range(1, 10):
        tier_info = TIER_CONFIG[tier]
        st = status.get(str(tier), {})
        state = st.get("state", "pending")
        icon = "[OK]" if state == "pass" else "[FAIL]" if state == "fail" else "[PENDING]"
        print(f"  {icon} Tier {tier}: {tier_info['name']}")
    passed = sum(1 for t in range(1, 10) if status.get(str(t), {}).get("state") == "pass")
    print(f"\n进度: {passed}/9 Tier 已PASS")
    print("=" * 60)


def merge_tiers(date_str: str) -> Path:
    status = load_status()
    not_passed = [t for t in range(1, 10) if status.get(str(t), {}).get("state") != "pass"]
    if not_passed:
        print(f"[ERROR] 以下Tier未PASS，无法合并: {not_passed}")
        return None

    parts = []
    parts.append(f"# Q5 回测验证与修正优化报告 — {date_str}\n")
    parts.append(f"> **生成方式**: 分Tier增量生成，每Tier独立审核后合并\n")
    parts.append(f"> **合并时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n")

    for tier in range(1, 10):
        tier_file = PROGRESS_DIR / TIER_CONFIG[tier]["file"]
        if tier_file.exists():
            parts.append(tier_file.read_text(encoding="utf-8"))
            parts.append("\n---\n\n")

    report_dir = REPORT_DIR / date_str
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"Q5_回测验证与修正优化报告_{date_str}.md"
    report_path.write_text("".join(parts), encoding="utf-8")

    print(f"[OK] 完整报告已合并: {report_path}")
    return report_path


def extract_product(report_path: Path, date_str: str):
    """运行extract_outputs.py生成Q5产物"""
    if not EXTRACT_SCRIPT.exists():
        print(f"[WARN] extract_outputs.py不存在，跳过产物提取")
        return

    cmd = [sys.executable, str(EXTRACT_SCRIPT), "--stage", "Q5", "--date", date_str]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if result.returncode == 0:
        print(f"[OK] Q5产物已提取")
    else:
        print(f"[WARN] Q5产物提取失败: {result.stderr[:200]}")


def run_pipeline(date_str: str, regen_tier: int | None, merge_only: bool):
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    status = load_status()

    if merge_only:
        report_path = merge_tiers(date_str)
        if report_path:
            extract_product(report_path, date_str)
        return

    print_progress(status)

    for tier in range(1, 10):
        tier_info = TIER_CONFIG[tier]
        tier_file = PROGRESS_DIR / tier_info["file"]

        need_gen = False
        if regen_tier == tier:
            need_gen = True
            print(f"\n[INFO] 强制重新生成 Tier {tier}")
        elif status.get(str(tier), {}).get("state") != "pass":
            need_gen = True
            print(f"\n[INFO] Tier {tier} 未PASS，需要生成")

        if not need_gen:
            print(f"\n[INFO] Tier {tier} 已PASS，跳过")
            continue

        print(f"\n{'='*60}")
        print(f"请生成: {tier_info['name']}")
        print(f"{'='*60}")
        print(f"要求: {tier_info['description']}")
        print(f"保存到: {tier_file}")
        print(f"\n生成完成后，按回车键继续审核...")

        if sys.stdin.isatty():
            input()
        else:
            print("[INFO] 非交互模式，假设文件已生成...")

        if not tier_file.exists():
            print(f"[ERROR] Tier {tier} 文件不存在")
            status[str(tier)] = {
                "state": "fail", "score": 0, "max_score": 0,
                "timestamp": datetime.now().isoformat(), "reason": "文件未生成",
            }
            save_status(status)
            continue

        print(f"\n[INFO] 运行 Tier {tier} 门控...")
        gate_result = run_gate(tier, tier_file)

        status[str(tier)] = {
            "state": "pass" if gate_result.get("passed") else "fail",
            "score": 0, "max_score": 0,
            "timestamp": datetime.now().isoformat(),
        }
        save_status(status)
        print_progress(status)

        if not gate_result.get("passed"):
            print(f"\n[FAIL] Tier {tier} 未通过！")
            return

    print("\n[OK] 所有Tier已PASS！开始合并...")
    report_path = merge_tiers(date_str)
    if report_path:
        extract_product(report_path, date_str)

    print("\n[OK] Q5增量生成流水线完成！")


def main():
    parser = argparse.ArgumentParser(description="Q5回测验证增量生成流水线")
    parser.add_argument("--date", required=True, help="报告日期 (YYYY-MM-DD)")
    parser.add_argument("--regen-tier", type=int, choices=range(1, 10), help="强制重新生成指定Tier")
    parser.add_argument("--merge-only", action="store_true", help="仅合并已PASS的Tier")
    args = parser.parse_args()
    run_pipeline(args.date, args.regen_tier, args.merge_only)


if __name__ == "__main__":
    main()
