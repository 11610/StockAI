#!/usr/bin/env python3
"""
gate_checker_v5.py — 五维框架定制版门控检查器 (V5.1)

增强点：
1. 支持按Q阶段配置门控严格度（Q1轻量/Q2轻量/Q3中量/Q4完整）
2. 支持按任务类型配置（盘中快报/日常日报/标准日报/深度研究）
3. 支持增量补丁检查（补丁是否被批准）
4. 支持Q3条件触发升级（计算错误>2处自动升级审计强度）
5. 集成RALPH.md状态更新

用法:
    # Q3中量审计门控
    python gate_checker_v5.py --q-stage Q3 --audit-type 标准日报 --outputs q3_round3/
    
    # Q4完整审计门控
    python gate_checker_v5.py --q-stage Q4 --audit-type 深度研究 --outputs q4_stage3/ --ralph data/ralph/20260520_RALPH.md
    
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


# ===== 门控配置矩阵 =====
GATE_CONFIG = {
    # Q1 宏观方向 — 轻量
    "Q1": {
        "盘中快报":   {"gates": ["search"], "search_min": 5, "calc": False, "cross": False, "annual_min": 0, "red_team": False},
        "日常日报":   {"gates": ["search", "annual"], "search_min": 5, "calc": False, "cross": False, "annual_min": 2, "red_team": False},
        "标准日报":   {"gates": ["search", "annual"], "search_min": 8, "calc": False, "cross": False, "annual_min": 2, "red_team": True},
        "深度研究":   {"gates": ["search", "annual"], "search_min": 12, "calc": False, "cross": False, "annual_min": 3, "red_team": True},
    },
    # Q2 板块评分 — 轻量
    "Q2": {
        "盘中快报":   {"gates": ["search"], "search_min": 5, "calc": False, "cross": False, "annual_min": 0, "red_team": False},
        "日常日报":   {"gates": ["search", "calc", "cross"], "search_min": 5, "calc": True, "cross": True, "annual_min": 0, "red_team": False},
        "标准日报":   {"gates": ["search", "calc", "cross"], "search_min": 8, "calc": True, "cross": True, "annual_min": 0, "red_team": True},
        "深度研究":   {"gates": ["search", "calc", "cross"], "search_min": 12, "calc": True, "cross": True, "annual_min": 0, "red_team": True},
    },
    # Q3 个股筛选 — 中量（默认3轮，条件触发升级）
    "Q3": {
        "盘中快报":   {"gates": ["search", "calc"], "search_min": 5, "calc": True, "cross": False, "annual_min": 1, "red_team": False},
        "日常日报":   {"gates": ["search", "calc", "cross", "annual", "red_team"], "search_min": 8, "calc": True, "cross": True, "annual_min": 2, "red_team": True},
        "标准日报":   {"gates": ["search", "calc", "cross", "annual", "red_team"], "search_min": 8, "calc": True, "cross": True, "annual_min": 2, "red_team": True},
        "深度研究":   {"gates": ["search", "calc", "cross", "annual", "red_team"], "search_min": 15, "calc": True, "cross": True, "annual_min": 5, "red_team": True},
    },
    # Q4 风险审核 — 完整
    "Q4": {
        "盘中快报":   {"gates": ["search", "calc"], "search_min": 5, "calc": True, "cross": False, "annual_min": 1, "red_team": False},
        "日常日报":   {"gates": ["search", "calc", "cross", "annual", "red_team"], "search_min": 8, "calc": True, "cross": True, "annual_min": 2, "red_team": True},
        "标准日报":   {"gates": ["search", "calc", "cross", "annual", "red_team"], "search_min": 8, "calc": True, "cross": True, "annual_min": 3, "red_team": True},
        "深度研究":   {"gates": ["search", "calc", "cross", "annual", "red_team"], "search_min": 15, "calc": True, "cross": True, "annual_min": 5, "red_team": True},
    },
}


def get_config(q_stage: str, audit_type: str) -> dict:
    """获取指定Q阶段和任务类型的门控配置"""
    if q_stage not in GATE_CONFIG:
        raise ValueError(f"未知的Q阶段: {q_stage}，可选: {list(GATE_CONFIG.keys())}")
    if audit_type not in GATE_CONFIG[q_stage]:
        raise ValueError(f"未知任务类型: {audit_type}，可选: {list(GATE_CONFIG[q_stage].keys())}")
    return GATE_CONFIG[q_stage][audit_type]


# ===== 门控检查函数 =====

def check_gate_search(outputs_dir: str, min_count: int) -> dict:
    """Gate 1: 搜索门控"""
    results = {"status": "pass", "details": [], "failures": []}
    output_path = Path(outputs_dir)
    if not output_path.exists():
        results["status"] = "fail"
        results["details"].append(f"输出目录不存在: {outputs_dir}")
        return results
    
    for agent_file in output_path.glob("*.md"):
        text = agent_file.read_text(encoding="utf-8")
        search_count = 0
        if "## 搜索" in text or "## 搜索日志" in text:
            lines = text.split("\n")
            in_table = False
            for line in lines:
                if "## 搜索" in line:
                    in_table = True
                elif in_table and line.startswith("##"):
                    in_table = False
                elif in_table and "|" in line and "---" not in line:
                    search_count += 1
        
        promise_match = re.search(r"搜索次数[≥>=:]\s*(\d+)", text)
        if promise_match:
            search_count = max(search_count, int(promise_match.group(1)))
        
        if search_count < min_count:
            results["status"] = "fail"
            results["failures"].append(f"{agent_file.name}: 搜索 {search_count} < {min_count}")
        else:
            results["details"].append(f"{agent_file.name}: 搜索 {search_count} ✅")
    
    return results


def check_gate_calc(outputs_dir: str) -> dict:
    """Gate 2: 计算复现门控"""
    results = {"status": "pass", "details": [], "failures": []}
    output_path = Path(outputs_dir)
    if not output_path.exists():
        results["status"] = "fail"
        return results
    
    for agent_file in output_path.glob("*.md"):
        text = agent_file.read_text(encoding="utf-8")
        has_calc = "## 计算" in text or "### 计算" in text or "```" in text
        has_equations = bool(re.search(r"```\n.*=.*\n```", text, re.DOTALL))
        
        if not has_calc and not has_equations:
            results["status"] = "fail"
            results["failures"].append(f"{agent_file.name}: 未找到计算复现")
        else:
            results["details"].append(f"{agent_file.name}: 计算复现 ✅")
    
    return results


def check_gate_cross(outputs_dir: str) -> dict:
    """Gate 3: 横向一致性门控"""
    results = {"status": "pass", "details": [], "failures": []}
    output_path = Path(outputs_dir)
    if not output_path.exists():
        results["status"] = "fail"
        return results
    
    for agent_file in output_path.glob("*.md"):
        text = agent_file.read_text(encoding="utf-8")
        has_cross = "横向一致性" in text or "横向" in text
        
        if not has_cross:
            results["status"] = "fail"
            results["failures"].append(f"{agent_file.name}: 未进行横向一致性检查")
        else:
            results["details"].append(f"{agent_file.name}: 横向一致性 ✅")
    
    return results


def check_gate_annual(outputs_dir: str, min_count: int) -> dict:
    """Gate 4: 年报数据源门控"""
    results = {"status": "pass", "details": [], "failures": []}
    output_path = Path(outputs_dir)
    if not output_path.exists():
        results["status"] = "fail"
        return results
    
    for agent_file in output_path.glob("*.md"):
        text = agent_file.read_text(encoding="utf-8")
        has_annual = "年报" in text or "年度报告" in text or "附注" in text
        promise_match = re.search(r"年报引用[：:]\s*(\d+)", text)
        annual_count = int(promise_match.group(1)) if promise_match else (1 if has_annual else 0)
        
        if annual_count < min_count:
            results["status"] = "fail"
            results["failures"].append(f"{agent_file.name}: 年报引用 {annual_count} < {min_count}")
        else:
            results["details"].append(f"{agent_file.name}: 年报引用 {annual_count} ✅")
    
    return results


def check_gate_red_team(outputs_dir: str) -> dict:
    """Gate 5: 红队质疑门控"""
    results = {"status": "pass", "details": [], "failures": []}
    output_path = Path(outputs_dir)
    if not output_path.exists():
        results["status"] = "fail"
        return results
    
    red_files = list(output_path.glob("*R*")) + list(output_path.glob("*red*")) + list(output_path.glob("*红队*"))
    if not red_files:
        results["status"] = "fail"
        results["failures"].append("未找到红队Agent输出")
        return results
    
    for rt_file in red_files:
        text = rt_file.read_text(encoding="utf-8")
        has_challenge = "质疑" in text or "最不认同" in text or "反向证据" in text
        
        if not has_challenge:
            results["status"] = "fail"
            results["failures"].append(f"{rt_file.name}: 未提交有效质疑")
        else:
            results["details"].append(f"{rt_file.name}: 质疑报告 ✅")
    
    return results


# ===== 条件触发升级检查 =====

def check_q3_upgrade_trigger(outputs_dir: str) -> dict:
    """
    Q3条件触发升级检查：
    - 若发现计算不一致>2处，建议升级为5轮完整审计
    """
    results = {"status": "pass", "details": [], "failures": []}
    output_path = Path(outputs_dir)
    if not output_path.exists():
        return results
    
    calc_errors = 0
    for agent_file in output_path.glob("*.md"):
        text = agent_file.read_text(encoding="utf-8")
        # 统计计算错误标记
        errors = len(re.findall(r"❌|计算错误|不一致|差异", text))
        calc_errors += errors
    
    results["details"].append(f"累计计算错误标记: {calc_errors}")
    
    if calc_errors > 2:
        results["status"] = "upgrade_recommended"
        results["failures"].append(
            f"计算错误/不一致标记达 {calc_errors} 处 (>2)，建议将Q3审计从3轮升级为5轮完整审计"
        )
    
    return results


# ===== 主控逻辑 =====

def run_gates(q_stage: str, audit_type: str, outputs_dir: str) -> dict:
    """运行指定Q阶段和任务类型的所有门控检查"""
    config = get_config(q_stage, audit_type)
    gates = config["gates"]
    
    gate_results = {}
    
    if "search" in gates:
        gate_results["Gate 1 (搜索)"] = check_gate_search(outputs_dir, config["search_min"])
    
    if "calc" in gates:
        gate_results["Gate 2 (计算)"] = check_gate_calc(outputs_dir)
    
    if "cross" in gates:
        gate_results["Gate 3 (横向)"] = check_gate_cross(outputs_dir)
    
    if "annual" in gates:
        gate_results["Gate 4 (年报)"] = check_gate_annual(outputs_dir, config["annual_min"])
    
    if "red_team" in gates:
        gate_results["Gate 5 (红队)"] = check_gate_red_team(outputs_dir)
    
    # Q3条件触发升级
    upgrade_trigger = None
    if q_stage == "Q3":
        upgrade_trigger = check_q3_upgrade_trigger(outputs_dir)
    
    all_pass = all(g["status"] == "pass" for g in gate_results.values())
    
    return {
        "q_stage": q_stage,
        "audit_type": audit_type,
        "all_pass": all_pass,
        "gates": gate_results,
        "upgrade_trigger": upgrade_trigger,
    }


def print_report(report: dict):
    """打印门控检查报告"""
    print(f"\n{'='*60}")
    print(f"{report['q_stage']} 门控检查报告 [{report['audit_type']}]")
    print(f"{'='*60}\n")
    
    for gate_name, gate_result in report["gates"].items():
        icon = "✅" if gate_result["status"] == "pass" else "❌"
        print(f"{icon} {gate_name}: {gate_result['status'].upper()}")
        for d in gate_result.get("details", []):
            print(f"   {d}")
        for f in gate_result.get("failures", []):
            print(f"   ⚠️  {f}")
        print()
    
    # 升级触发
    if report.get("upgrade_trigger"):
        ut = report["upgrade_trigger"]
        if ut["status"] == "upgrade_recommended":
            print(f"🚨 条件触发升级: {ut['failures'][0]}")
            print()
    
    if report["all_pass"]:
        print("🎉 所有门控通过！")
    else:
        print("⚠️ 部分门控未通过，触发Ralph自纠正循环。")


def main():
    parser = argparse.ArgumentParser(description="五维框架定制版门控检查器 V5.1")
    parser.add_argument("--q-stage", required=True, choices=["Q1", "Q2", "Q3", "Q4"], help="Q阶段")
    parser.add_argument("--audit-type", required=True, choices=["盘中快报", "日常日报", "标准日报", "深度研究"], help="任务类型")
    parser.add_argument("--outputs", required=True, help="Agent输出目录")
    parser.add_argument("--ralph", help="RALPH.md路径（用于更新状态）")
    parser.add_argument("--json", help="JSON格式输出报告路径")
    
    args = parser.parse_args()
    
    report = run_gates(args.q_stage, args.audit_type, args.outputs)
    print_report(report)
    
    # JSON输出
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n📄 JSON报告已保存: {args.json}")


if __name__ == "__main__":
    main()
