#!/usr/bin/env python3
"""
多Agent自动编排辅助脚本 — 方式A（总指挥Agent自动调度）

职责:
  1. 状态机管理（idle → Q1 → Q2 → Q3 → Q4 → Fresh Context → Q5 → done）
  2. 产物轮询（检查data/products/下产物是否生成）
  3. 门控自动运行（每阶段完成后自动调用门控脚本）
  4. Agent数量动态计算（根据板块数/候选股数计算需要多少Agent）

用法:
  # 在当前对话中，总指挥Agent调用此脚本检查状态和产物
  python tools/auto_multi_agent.py --date 2026-05-22 --check-state
  python tools/auto_multi_agent.py --date 2026-05-22 --check-product macro
  python tools/auto_multi_agent.py --date 2026-05-22 --run-gate Q1 "报告/..."
  python tools/auto_multi_agent.py --date 2026-05-22 --calc-agents --sectors 5 --candidates 8

作者: 总指挥Agent自动调度系统
版本: 1.0
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path("D:/StockAI")
PRODUCTS_DIR = PROJECT_ROOT / "data" / "products"
STATE_DIR = PROJECT_ROOT / "data" / "state"
REPORT_DIR = PROJECT_ROOT / "报告"
GATE_DIR = PROJECT_ROOT / "审计" / "quality_gates"
EXTRACT_SCRIPT = PROJECT_ROOT / "tools" / "extract_outputs.py"

# 状态机定义
STATES = ["idle", "macro_done", "sector_done", "stock_done", "review_done",
          "fresh_context_done", "backtest_done", "report_done"]

# 门控脚本映射
GATE_MAP = {
    "Q1": ("quality_gate.py", "Q1 宏观方向"),
    "Q2": ("q2_sector_gate.py", "Q2 板块分析"),
    "Q3": ("q3_stock_gate_v2.py", "Q3 个股筛选"),
    "Q4": ("q4_review_gate_v2.py", "Q4 风险审核"),
    "Q5": ("q5_backtest_gate_v2.py", "Q5 回测验证"),
}

# 产物文件映射
PRODUCT_MAP = {
    "macro": "macro_{DATE}.json",
    "sector": "sector_{DATE}.json",
    "stock": "stock_{DATE}.json",
    "review": "review_{DATE}.json",
    "feedback": "feedback_{DATE}.json",
}


# =============================================================================
# 状态机管理
# =============================================================================

class StateManager:
    def __init__(self, date_str: str):
        self.date_str = date_str
        self.state_file = STATE_DIR / f"state_{date_str}.json"
        self.state = self._load_state()

    def _load_state(self) -> str:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        if self.state_file.exists():
            try:
                data = json.loads(self.state_file.read_text(encoding="utf-8"))
                return data.get("state", "idle")
            except Exception:
                pass
        # 从产物推断状态
        return self._infer_state()

    def _infer_state(self) -> str:
        """从产物文件推断当前状态"""
        date_str = self.date_str
        checks = [
            ("feedback", "backtest_done"),
            ("review", "review_done"),
            ("stock", "stock_done"),
            ("sector", "sector_done"),
            ("macro", "macro_done"),
        ]
        inferred = "idle"
        for agent_type, state in checks:
            product = self._load_product(agent_type)
            if product is not None:
                inferred = state
            else:
                break
        return inferred

    def _load_product(self, agent_type: str) -> dict | None:
        filename = PRODUCT_MAP.get(agent_type, "").format(DATE=self.date_str)
        path = PRODUCTS_DIR / filename
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return None

    def transition(self, new_state: str):
        """推进状态机"""
        if new_state not in STATES:
            raise ValueError(f"未知状态: {new_state}")
        self.state = new_state
        payload = {
            "state": new_state,
            "timestamp": datetime.now().isoformat(),
            "analysis_date": self.date_str,
        }
        self.state_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[STATE] {self.date_str}: {new_state}")

    def get_next_step(self) -> str:
        """获取下一步"""
        idx = STATES.index(self.state)
        return "complete" if idx >= len(STATES) - 1 else STATES[idx + 1]

    def is_complete(self) -> bool:
        return self.state == "report_done"


# =============================================================================
# 产物检查
# =============================================================================

def check_product(date_str: str, agent_type: str) -> dict:
    """检查指定Agent产物是否存在且完整"""
    filename = PRODUCT_MAP.get(agent_type, "").format(DATE=date_str)
    path = PRODUCTS_DIR / filename

    if not path.exists():
        return {"exists": False, "valid": False, "error": "产物不存在"}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        # 基础完整性检查
        has_date = "date" in data
        has_content = len(data) > 1
        return {
            "exists": True,
            "valid": has_date and has_content,
            "fields_count": len(data),
            "path": str(path),
        }
    except Exception as e:
        return {"exists": True, "valid": False, "error": str(e)}


def check_all_products(date_str: str) -> dict:
    """检查所有阶段产物"""
    results = {}
    for agent_type in PRODUCT_MAP:
        results[agent_type] = check_product(date_str, agent_type)
    return results


# =============================================================================
# 门控自动运行
# =============================================================================

def run_gate(stage: str, report_path: Path) -> dict:
    """运行指定阶段的门控"""
    gate_script, gate_name = GATE_MAP.get(stage, (None, None))
    if not gate_script:
        return {"error": f"未知阶段: {stage}"}

    gate_path = GATE_DIR / gate_script
    if not gate_path.exists():
        return {"error": f"门控脚本不存在: {gate_path}"}

    cmd = [sys.executable, str(gate_path), str(report_path)]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")

    return {
        "stage": stage,
        "gate_name": gate_name,
        "passed": result.returncode == 0,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def auto_run_gates(date_str: str) -> dict:
    """自动运行所有已生成报告的门控"""
    report_dir = REPORT_DIR / date_str
    if not report_dir.exists():
        return {"error": "报告目录不存在"}

    results = {}
    for stage, (pattern_keyword, _) in [
        ("Q1", "指数方向"),
        ("Q2", "板块"),
        ("Q3", "个股"),
        ("Q4", "风险审核"),
        ("Q5", "回测"),
    ]:
        # 查找对应报告
        matches = list(report_dir.glob("*.md"))
        report = None
        for m in matches:
            if pattern_keyword in m.name:
                report = m
                break

        if report:
            results[stage] = run_gate(stage, report)
        else:
            results[stage] = {"skipped": True, "reason": "报告未找到"}

    return results


# =============================================================================
# Agent数量动态计算
# =============================================================================

def calc_agent_counts(sectors: int = 0, candidates: int = 0) -> dict:
    """根据板块数和候选股数计算需要启动的Agent数量"""
    return {
        "macro_analyst": 1,
        "sector_scout": max(1, sectors),  # 每板块1个
        "stock_picker": max(1, (candidates + 2) // 3),  # 每3只1个
        "stock_reviewer": 1,
        "fresh_context_auditor": 4,  # 固定4个独立视角
        "calc_verifier": candidates if candidates > 0 else 1,  # 每只标的1个
        "backtest_feedback": 1,
        "total": 1 + max(1, sectors) + max(1, (candidates + 2) // 3) + 1 + 4 + candidates + 1,
    }


# =============================================================================
# 产物自动提取
# =============================================================================

def auto_extract(date_str: str) -> dict:
    """自动运行extract_outputs.py提取所有产物"""
    if not EXTRACT_SCRIPT.exists():
        return {"error": "extract_outputs.py不存在"}

    cmd = [sys.executable, str(EXTRACT_SCRIPT), "--auto", "--date", date_str]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")

    try:
        output = json.loads(result.stdout)
    except Exception:
        output = {"stdout": result.stdout, "stderr": result.stderr}

    return {
        "passed": result.returncode == 0,
        "output": output,
    }


# =============================================================================
# 主函数
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="多Agent自动编排辅助脚本")
    parser.add_argument("--date", required=True, help="分析日期 YYYY-MM-DD")
    parser.add_argument("--check-state", action="store_true", help="检查当前状态")
    parser.add_argument("--check-product", choices=list(PRODUCT_MAP.keys()), help="检查指定产物")
    parser.add_argument("--check-all-products", action="store_true", help="检查所有产物")
    parser.add_argument("--run-gate", nargs=2, metavar=("STAGE", "REPORT"), help="运行门控")
    parser.add_argument("--auto-run-gates", action="store_true", help="自动运行所有门控")
    parser.add_argument("--calc-agents", action="store_true", help="计算Agent数量")
    parser.add_argument("--sectors", type=int, default=0, help="板块数量")
    parser.add_argument("--candidates", type=int, default=0, help="候选股数量")
    parser.add_argument("--transition", choices=STATES, help="推进状态机")
    parser.add_argument("--auto-extract", action="store_true", help="自动提取产物")
    parser.add_argument("--next-step", action="store_true", help="获取下一步")

    args = parser.parse_args()
    date_str = args.date

    sm = StateManager(date_str)

    if args.check_state:
        print(json.dumps({
            "state": sm.state,
            "next_step": sm.get_next_step(),
            "is_complete": sm.is_complete(),
        }, ensure_ascii=False, indent=2))

    elif args.check_product:
        result = check_product(date_str, args.check_product)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif args.check_all_products:
        results = check_all_products(date_str)
        print(json.dumps(results, ensure_ascii=False, indent=2))

    elif args.run_gate:
        stage, report = args.run_gate
        result = run_gate(stage, Path(report))
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif args.auto_run_gates:
        results = auto_run_gates(date_str)
        print(json.dumps(results, ensure_ascii=False, indent=2))

    elif args.calc_agents:
        counts = calc_agent_counts(args.sectors, args.candidates)
        print(json.dumps(counts, ensure_ascii=False, indent=2))

    elif args.transition:
        sm.transition(args.transition)
        print(json.dumps({"state": sm.state, "ok": True}, ensure_ascii=False))

    elif args.auto_extract:
        result = auto_extract(date_str)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif args.next_step:
        print(json.dumps({
            "current": sm.state,
            "next": sm.get_next_step(),
        }, ensure_ascii=False, indent=2))

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
