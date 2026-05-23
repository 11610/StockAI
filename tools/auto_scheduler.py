#!/usr/bin/env python3
"""
自动化调度脚本 — Q1-Q4全链路自动执行 V2.0

模式:
  post-q1q4   Q1-Q4产物生成后: 运行 template_gate.py 检查各产物
  post-market 每日收盘后: 读取本地数据（如果需要）
  full        全量检查
  trend       查看趋势（如果有本地数据）

数据说明:
  所有市场数据从本地CSV读取(data/inputs/)，不联网。
  数据需提前从Wind/Choice导出或手动录入，已由人工复核。
  缺失数据时先生成模板: python tools/fetch_market_data.py --date YYYY-MM-DD --template

用法:
    # Q1-Q4生成后，自动检查产物
    python tools/auto_scheduler.py post-q1q4 --date 2026-05-22

    # 收盘后自动执行: 读取本地数据
    python tools/auto_scheduler.py post-market --date 2026-05-22

    # 全量执行
    python tools/auto_scheduler.py full --date 2026-05-22

    # 仅查看趋势
    python tools/auto_scheduler.py trend --days 20

    # 预览执行步骤(不实际运行)
    python tools/auto_scheduler.py post-market --date 2026-05-22 --dry-run
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path("D:/StockAI")
FETCH_SCRIPT = PROJECT_ROOT / "tools" / "fetch_market_data.py"
TEMPLATE_GATE_SCRIPT = PROJECT_ROOT / "tools" / "template_gate.py"

PRODUCTS_DIR = PROJECT_ROOT / "data" / "products"
MARKET_DIR = PROJECT_ROOT / "data" / "market_data"
ACCURACY_DIR = PROJECT_ROOT / "data" / "accuracy_metrics"
ACCURACY_DIR_LEGACY = PROJECT_ROOT / "data" / "prediction_registry" / "accuracy_metrics"
PROGRESS_DIR = PROJECT_ROOT / "data" / "progress"
REPORT_DIR = PROJECT_ROOT / "报告"


class Colors:
    OK = "[OK]"
    FAIL = "[FAIL]"
    WARN = "[WARN]"
    INFO = "[INFO]"


def run_cmd(cmd: list[str], dry_run: bool = False) -> bool:
    """运行子命令，支持dry-run模式"""
    cmd_str = " ".join(cmd)
    if dry_run:
        print(f"  [DRY-RUN] {cmd_str}")
        return True

    print(f"  [EXEC] {cmd_str}")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.stdout:
            for line in r.stdout.strip().split("\n"):
                print(f"    {line}")
        if r.stderr and r.returncode != 0:
            for line in r.stderr.strip().split("\n"):
                print(f"    [STDERR] {line}")
        return r.returncode == 0
    except Exception as e:
        print(f"  [FAIL] 命令执行异常: {e}")
        return False


def check_products_exist(date_str: str) -> dict[str, bool]:
    """检查Q1-Q4产物是否存在"""
    exists = {}
    for i in range(1, 5):
        path = PRODUCTS_DIR / date_str / f"Q{i}_product.json"
        exists[f"Q{i}"] = path.exists()
    return exists


def check_market_data_exists(date_str: str) -> bool:
    """检查市场数据是否存在"""
    return (MARKET_DIR / f"{date_str}.json").exists()


def check_accuracy_exists(date_str: str) -> bool:
    """检查对比结果是否存在"""
    path = ACCURACY_DIR / f"{date_str}.json"
    if path.exists():
        return True
    return (ACCURACY_DIR_LEGACY / f"{date_str}.json").exists()


def find_report_files(date_str: str) -> dict[str, list[Path]]:
    """在报告目录下查找Q1-Q4对应的markdown报告文件"""
    report_dir = REPORT_DIR / date_str
    result = {"Q1": [], "Q2": [], "Q3": [], "Q4": []}
    if not report_dir.exists():
        return result

    keywords = {
        "Q1": ["指数方向预测", "五维融合深度分析"],
        "Q2": ["板块分析", "五维评分"],
        "Q3": ["个股深度筛选", "个股筛选与推荐"],
        "Q4": ["个股风险审核", "风险审核报告"],
    }

    for fpath in report_dir.glob("*.md"):
        name = fpath.name
        for stage, kws in keywords.items():
            if any(kw in name for kw in kws):
                result[stage].append(fpath)
                break
    return result


def mode_post_q1q4(date_str: str, dry_run: bool = False) -> bool:
    """Q1-Q4生成后: 运行 template_gate.py 检查各产物"""
    print(f"\n{'='*60}")
    print(f"[MODE] post-q1q4 — 检查Q1-Q4产物 {date_str}")
    print(f"{'='*60}")

    exists = check_products_exist(date_str)
    reports = find_report_files(date_str)
    all_ok = True

    for stage in ["Q1", "Q2", "Q3", "Q4"]:
        if not exists[stage]:
            print(f"  [SKIP] {stage}产物不存在，跳过检查")
            continue

        print(f"\n[INFO] 检查 {stage} 产物...")
        stage_reports = reports.get(stage, [])

        if not stage_reports:
            print(f"  [WARN] {stage}产物存在但未找到对应报告文件，跳过template_gate检查")
            continue

        for rpath in stage_reports:
            ok = run_cmd([sys.executable, str(TEMPLATE_GATE_SCRIPT), str(rpath), "--json"], dry_run)
            if not ok:
                all_ok = False
                print(f"  [FAIL] {stage} 报告未通过模板门控: {rpath.name}")
            else:
                print(f"  [OK] {stage} 报告通过模板门控: {rpath.name}")

    passed = sum(1 for v in exists.values() if v)
    print(f"\n[INFO] 已检查 {passed}/4 个阶段的产物")
    return all_ok


def mode_post_q5(date_str: str, dry_run: bool = False) -> bool:
    """Q5生成后: 运行q5门控 + 提取产物"""
    print(f"\n{'='*60}")
    print(f"[MODE] post-q5 — Q5回测验证 {date_str}")
    print(f"{'='*60}")

    Q5_GATE_SCRIPT = PROJECT_ROOT / "审计" / "quality_gates" / "q5_backtest_gate_v2.py"
    EXTRACT_SCRIPT = PROJECT_ROOT / "tools" / "extract_outputs.py"
    Q5_PRODUCT_DIR = PROJECT_ROOT / "data" / "products" / date_str

    # 查找Q5报告
    report_dir = REPORT_DIR / date_str
    q5_reports = []
    if report_dir.exists():
        for fpath in report_dir.glob("*.md"):
            name = fpath.name.lower()
            if any(k in name for k in ['回测', 'backtest', '验证', 'q5']):
                q5_reports.append(fpath)

    if not q5_reports:
        print(f"  [SKIP] 未找到Q5报告，跳过")
        return True

    all_ok = True
    for rpath in q5_reports:
        print(f"\n[INFO] 运行Q5门控: {rpath.name}")
        if Q5_GATE_SCRIPT.exists():
            ok = run_cmd([sys.executable, str(Q5_GATE_SCRIPT), str(rpath)], dry_run)
            if not ok:
                all_ok = False
                print(f"  [FAIL] Q5门控未通过: {rpath.name}")
            else:
                print(f"  [OK] Q5门控通过: {rpath.name}")
        else:
            print(f"  [WARN] Q5门控脚本不存在，跳过门控检查")

        # 提取产物
        if EXTRACT_SCRIPT.exists():
            print(f"  [INFO] 提取Q5产物...")
            ok = run_cmd([sys.executable, str(EXTRACT_SCRIPT), "--stage", "Q5", "--date", date_str], dry_run)
            if ok:
                print(f"  [OK] Q5产物提取完成")
            else:
                print(f"  [WARN] Q5产物提取失败")

    # 检查Q5产物存在性
    q5_product = Q5_PRODUCT_DIR / "Q5_product.json"
    if q5_product.exists():
        print(f"  [OK] Q5产物已生成: {q5_product}")
    else:
        print(f"  [WARN] Q5产物未生成: {q5_product}")

    return all_ok


def mode_post_market(date_str: str, dry_run: bool = False, skip_fetch: bool = False) -> bool:
    """收盘后: 读取本地数据（如需要）"""
    print(f"\n{'='*60}")
    print(f"[MODE] post-market — 收盘后自动流程 {date_str}")
    print(f"{'='*60}")

    all_ok = True

    # Step 1: 拉取收盘数据（如需要）
    if skip_fetch:
        print(f"\n[INFO] 跳过数据拉取(--skip-fetch)")
    elif check_market_data_exists(date_str):
        print(f"\n[INFO] 市场数据已存在，跳过拉取")
    else:
        print(f"\n[STEP 1/1] 拉取收盘数据...")
        ok = run_cmd([sys.executable, str(FETCH_SCRIPT), "--date", date_str], dry_run)
        if not ok:
            print(f"  [FAIL] 数据拉取失败")
            all_ok = False

    print(f"\n[INFO] post-market 完成。本地数据已就绪（如已拉取）。")
    print(f"  [HINT] 对比与趋势功能因 prediction_registry 归档已暂时移除。")
    return all_ok


def mode_full(date_str: str, dry_run: bool = False, skip_fetch: bool = False) -> bool:
    """全量执行"""
    print(f"\n{'='*60}")
    print(f"[MODE] full — 全量执行 {date_str}")
    print(f"{'='*60}")

    ok1 = mode_post_q1q4(date_str, dry_run)
    ok2 = mode_post_market(date_str, dry_run, skip_fetch)

    if ok1 and ok2:
        print(f"\n[OK] 全量执行完成")
    else:
        print(f"\n[WARN] 全量执行部分失败")

    return ok1 and ok2


def mode_trend(days: int = 20, dry_run: bool = False) -> bool:
    """查看趋势（基于本地accuracy_metrics数据）"""
    print(f"\n{'='*60}")
    print(f"[MODE] trend — 最近{days}日准确率趋势")
    print(f"{'='*60}")

    if dry_run:
        print(f"  [DRY-RUN] 将读取本地 accuracy_metrics 并展示趋势")
        return True

    search_dirs = [ACCURACY_DIR, ACCURACY_DIR_LEGACY]
    all_files = []
    for d in search_dirs:
        if d.exists():
            all_files.extend(d.glob("*.json"))

    # 去重（同名文件优先使用新路径）
    seen = set()
    unique_files = []
    for fpath in sorted(all_files, key=lambda p: p.name, reverse=True):
        if fpath.name not in seen:
            seen.add(fpath.name)
            unique_files.append(fpath)

    recent_files = sorted(unique_files, key=lambda p: p.name, reverse=True)[:days]

    if not recent_files:
        print(f"  [WARN] 未找到任何 accuracy_metrics 数据文件")
        return False

    print(f"\n  日期         | 方向准确率 | A轨板块胜率 | A轨个股胜率 | 排除准确率 | 买入胜率")
    print(f"  {'-'*75}")

    for fpath in recent_files:
        date_str = fpath.stem
        try:
            data = json.loads(fpath.read_text(encoding="utf-8"))
            comps = data.get("comparisons", {})
            q1 = comps.get("q1", {})
            q2 = comps.get("q2", {})
            q3 = comps.get("q3", {})
            q4 = comps.get("q4", {})

            dir_acc = q1.get("direction_accuracy", 0) * 100
            sec_wr = q2.get("a_track_win_rate", 0) * 100
            stk_wr = q3.get("a_track_win_rate", 0) * 100
            elim_acc = q4.get("elimination_accuracy", 0) * 100
            buy_wr = q4.get("buy_win_rate", 0) * 100

            print(
                f"  {date_str} | {dir_acc:>7.1f}% | {sec_wr:>10.1f}% | "
                f"{stk_wr:>10.1f}% | {elim_acc:>9.1f}% | {buy_wr:>7.1f}%"
            )
        except Exception as e:
            print(f"  {date_str} | 读取失败: {e}")

    print(f"\n  [INFO] 基于本地 accuracy_metrics 数据（共{len(recent_files)}条）")
    return True


def main():
    parser = argparse.ArgumentParser(
        description="Q1-Q4全链路自动调度脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python tools/auto_scheduler.py post-q1q4 --date 2026-05-22
  python tools/auto_scheduler.py post-market --date 2026-05-22
  python tools/auto_scheduler.py full --date 2026-05-22
  python tools/auto_scheduler.py trend --days 20
        """,
    )
    parser.add_argument("mode", choices=["post-q1q4", "post-q5", "post-market", "full", "trend"],
                        help="执行模式")
    parser.add_argument("--date", help="日期 YYYY-MM-DD (post-q1q4/post-market/full需要)")
    parser.add_argument("--days", type=int, default=20, help="趋势分析天数 (trend模式)")
    parser.add_argument("--dry-run", action="store_true", help="预览执行步骤，不实际运行")
    parser.add_argument("--skip-fetch", action="store_true", help="跳过数据拉取(如果已有市场数据)")
    args = parser.parse_args()

    # 日期参数校验
    if args.mode in ("post-q1q4", "post-q5", "post-market", "full"):
        if not args.date:
            print("[FAIL] 此模式需要 --date 参数")
            sys.exit(1)

    # 路由到对应模式
    success = False
    if args.mode == "post-q1q4":
        success = mode_post_q1q4(args.date, args.dry_run)
    elif args.mode == "post-q5":
        success = mode_post_q5(args.date, args.dry_run)
    elif args.mode == "post-market":
        success = mode_post_market(args.date, args.dry_run, args.skip_fetch)
    elif args.mode == "full":
        success = mode_full(args.date, args.dry_run, args.skip_fetch)
    elif args.mode == "trend":
        success = mode_trend(args.days, args.dry_run)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
