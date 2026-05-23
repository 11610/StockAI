#!/usr/bin/env python3
"""
Q1 宏观方向预测 — 增量生成流水线 (V1.0)

工作流:
  1. 分4个Tier生成，每Tier生成后立即审核
  2. FAIL则要求重新生成该Tier（不废弃已PASS的Tier）
  3. 全部PASS后自动合并为完整报告

用法:
    # 完整流程（从断点继续）
    python tools/incremental_q1_pipeline.py --date 2026-05-22

    # 强制重新生成某个Tier
    python tools/incremental_q1_pipeline.py --date 2026-05-22 --regen-tier 3

    # 仅合并已PASS的Tier（不生成新内容）
    python tools/incremental_q1_pipeline.py --date 2026-05-22 --merge-only

目录结构:
    data/progress/
      q1_tier1.md          # Tier 1: 数据基座
      q1_tier2.md          # Tier 2: 五维框架融合分析
      q1_tier3.md          # Tier 3: V5.1审计增强
      q1_tier4.md          # Tier 4: 支撑/压力计算与方向预判
      q1_status.json       # 各Tier状态记录
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# ===== 配置 =====
PROJECT_ROOT = Path("D:/StockAI")
PROGRESS_DIR = PROJECT_ROOT / "data" / "progress"
REPORT_DIR = PROJECT_ROOT / "报告"
GATE_SCRIPT = PROJECT_ROOT / "审计" / "quality_gates" / "quality_gate.py"

TIER_CONFIG = {
    1: {
        "name": "Tier 1: 数据基座",
        "file": "q1_tier1.md",
        "description": "五维数据收集 + 指数收盘数据",
        "prompt_hint": "Step 1: 数据基座（五维数据收集）",
    },
    2: {
        "name": "Tier 2: 五维框架融合分析",
        "file": "q1_tier2.md",
        "description": "投资框架 + 周期框架 + 财报验证 + 历史类比 + 宏观因子",
        "prompt_hint": "Step 2: 五维知识库框架融合分析",
    },
    3: {
        "name": "Tier 3: V5.1审计增强",
        "file": "q1_tier3.md",
        "description": "假设锚定表 + 敏感性分析 + 红队看空理由",
        "prompt_hint": "Step 3: V5.1审计增强",
    },
    4: {
        "name": "Tier 4: 支撑/压力计算与方向预判",
        "file": "q1_tier4.md",
        "description": "5种支撑/压力计算方法 + 指数方向预判 + 仓位建议",
        "prompt_hint": "Step 4: 指数方向预判",
    },
}


def load_status() -> dict:
    """加载各Tier状态"""
    status_file = PROGRESS_DIR / "q1_status.json"
    if status_file.exists():
        return json.loads(status_file.read_text(encoding="utf-8"))
    return {str(t): {"state": "pending", "score": 0, "max_score": 0, "timestamp": ""} for t in TIER_CONFIG}


def save_status(status: dict):
    """保存各Tier状态"""
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    status_file = PROGRESS_DIR / "q1_status.json"
    status_file.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")


def run_gate(tier: int, tier_file: Path) -> dict:
    """运行对应Tier的门控"""
    if not GATE_SCRIPT.exists():
        print(f"[ERROR] 门控脚本不存在: {GATE_SCRIPT}")
        return {"passed": False, "error": "门控脚本不存在"}

    cmd = [
        sys.executable,
        str(GATE_SCRIPT),
        "--q-stage", "Q1",
        "--tier", str(tier),
        "--report", str(tier_file),
        "--json", str(PROGRESS_DIR / f"q1_tier{tier}_gate.json"),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    gate_json = PROGRESS_DIR / f"q1_tier{tier}_gate.json"
    if gate_json.exists():
        return json.loads(gate_json.read_text(encoding="utf-8"))
    return {"passed": False, "error": "门控未生成结果文件"}


def check_tier(tier: int) -> dict:
    """检查指定Tier的状态"""
    tier_info = TIER_CONFIG[tier]
    tier_file = PROGRESS_DIR / tier_info["file"]

    if not tier_file.exists():
        return {"state": "pending", "reason": "文件不存在"}

    gate_result = run_gate(tier, tier_file)
    return {
        "state": "pass" if gate_result.get("passed") else "fail",
        "score": gate_result.get("score", 0),
        "max_score": gate_result.get("max_score", 0),
        "score_pct": gate_result.get("score_pct", 0),
        "gate_result": gate_result,
    }


def print_progress(status: dict):
    """打印当前进度"""
    print("\n" + "=" * 60)
    print("Q1 增量生成流水线 — 当前进度")
    print("=" * 60)

    for tier in range(1, 5):
        tier_info = TIER_CONFIG[tier]
        st = status.get(str(tier), {})
        state = st.get("state", "pending")

        if state == "pass":
            icon = "[OK]"
            detail = f"{st.get('score', 0)}/{st.get('max_score', 0)} ({st.get('score_pct', 0)}%)"
        elif state == "fail":
            icon = "[FAIL]"
            detail = f"{st.get('score', 0)}/{st.get('max_score', 0)} ({st.get('score_pct', 0)}%)"
        else:
            icon = "[PENDING]"
            detail = "待生成"

        print(f"  {icon} Tier {tier}: {tier_info['name']} — {detail}")

    passed = sum(1 for t in range(1, 5) if status.get(str(t), {}).get("state") == "pass")
    print(f"\n进度: {passed}/4 Tier 已PASS")
    print("=" * 60)


def merge_tiers(date_str: str) -> Path:
    """合并所有已PASS的Tier为完整报告"""
    status = load_status()

    # 检查是否全部PASS
    not_passed = [t for t in range(1, 5) if status.get(str(t), {}).get("state") != "pass"]
    if not_passed:
        print(f"[ERROR] 以下Tier未PASS，无法合并: {not_passed}")
        return None

    # 读取各Tier内容
    parts = []
    parts.append(f"# Q1 宏观方向预测 — {date_str}\n")
    parts.append("> **生成方式**: 分Tier增量生成，每Tier独立审核后合并\n")
    parts.append(f"> **合并时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n")

    for tier in range(1, 5):
        tier_file = PROGRESS_DIR / TIER_CONFIG[tier]["file"]
        content = tier_file.read_text(encoding="utf-8")
        parts.append(content)
        parts.append("\n---\n\n")

    # 写入最终报告
    report_dir = REPORT_DIR / date_str
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"指数方向预测_{date_str}_五维融合深度分析.md"
    report_path.write_text("".join(parts), encoding="utf-8")

    print(f"[OK] 完整报告已合并: {report_path}")
    return report_path


def run_pipeline(date_str: str, regen_tier: int | None, merge_only: bool):
    """运行完整流水线"""
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    status = load_status()

    if merge_only:
        merge_tiers(date_str)
        return

    print_progress(status)

    # 逐个Tier处理
    for tier in range(1, 5):
        tier_info = TIER_CONFIG[tier]
        tier_file = PROGRESS_DIR / tier_info["file"]

        # 判断是否需要生成/重新生成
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

        # 提示用户生成该Tier
        print(f"\n{'='*60}")
        print(f"请生成: {tier_info['name']}")
        print(f"{'='*60}")
        print(f"提示: {tier_info['prompt_hint']}")
        print(f"要求:")
        print(f"  - 生成内容保存到: {tier_file}")
        print(f"  - 最低行数: 根据模板要求")
        print(f"  - 必须包含: {tier_info['description']}")
        print(f"\n生成完成后，按回车键继续审核...")

        # 等待用户确认（实际使用时由外部流程调用）
        if sys.stdin.isatty():
            input()
        else:
            print("[INFO] 非交互模式，假设文件已生成...")

        # 检查文件是否存在
        if not tier_file.exists():
            print(f"[ERROR] Tier {tier} 文件不存在: {tier_file}")
            status[str(tier)] = {
                "state": "fail",
                "score": 0,
                "max_score": 0,
                "score_pct": 0,
                "timestamp": datetime.now().isoformat(),
                "reason": "文件未生成",
            }
            save_status(status)
            continue

        # 运行门控
        print(f"\n[INFO] 运行 Tier {tier} 门控...")
        result = check_tier(tier)

        status[str(tier)] = {
            "state": result["state"],
            "score": result["score"],
            "max_score": result["max_score"],
            "score_pct": result["score_pct"],
            "timestamp": datetime.now().isoformat(),
        }
        save_status(status)
        print_progress(status)

        if result["state"] != "pass":
            print(f"\n[FAIL] Tier {tier} 未通过！")
            print("请根据门控输出修正后，重新运行本脚本（会自动重新检查）")
            print(f"或强制重新生成: python tools/incremental_q1_pipeline.py --date {date_str} --regen-tier {tier}")
            return

    # 全部PASS，合并报告
    print("\n[OK] 所有Tier已PASS！开始合并...")
    merge_tiers(date_str)

    # 运行完整报告门控
    report_dir = REPORT_DIR / date_str
    report_path = report_dir / f"指数方向预测_{date_str}_五维融合深度分析.md"
    if report_path.exists():
        print("\n[INFO] 运行完整报告门控...")
        cmd = [
            sys.executable,
            str(GATE_SCRIPT),
            "--q-stage", "Q1",
            "--report", str(report_path),
        ]
        subprocess.run(cmd, encoding="utf-8")

    print("\n[OK] Q1增量生成流水线完成！")


def main():
    parser = argparse.ArgumentParser(description="Q1宏观方向预测增量生成流水线")
    parser.add_argument("--date", required=True, help="报告日期 (YYYY-MM-DD)")
    parser.add_argument("--regen-tier", type=int, choices=[1, 2, 3, 4], help="强制重新生成指定Tier")
    parser.add_argument("--merge-only", action="store_true", help="仅合并已PASS的Tier")

    args = parser.parse_args()
    run_pipeline(args.date, args.regen_tier, args.merge_only)


if __name__ == "__main__":
    main()
