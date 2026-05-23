#!/usr/bin/env python3
"""
quality_gate.py — Q1-Q4 报告质量门控 (V2.1)

核心变更 (V2.1):
  - 移除数据正确性检查（数据维度覆盖、数字存在性、单位标注）
  - 保留并强化过程质量检查（强制章节、禁止偷懒、数据合规）
  - 新增执行纪律检查（联网、多轮复核、分部输出、反向审核）
  - 简化评分：FAIL = 强制章节缺失 或 禁止项触发 或 执行纪律缺失

支持：
  1. 完整报告检查（默认）
  2. 分Tier检查（Q1 --tier 1/2/3/4）

用法:
    # 完整报告检查
    python quality_gate.py --q-stage Q1 --report "报告/.../指数方向预测_..."

    # 分Tier检查（增量生成用）
    python quality_gate.py --q-stage Q1 --tier 1 --report "data/progress/q1_tier1.md"
    python quality_gate.py --q-stage Q1 --tier 2 --report "data/progress/q1_tier2.md"
    python quality_gate.py --q-stage Q1 --tier 3 --report "data/progress/q1_tier3.md"
    python quality_gate.py --q-stage Q1 --tier 4 --report "data/progress/q1_tier4.md"

    # 其他Q阶段
    python quality_gate.py --q-stage Q2 --report "报告/.../板块分析_..."
    python quality_gate.py --q-stage Q3 --report "报告/.../个股深度筛选_..."
    python quality_gate.py --q-stage Q4 --report "报告/.../个股风险审核_..."
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")


# ===== Q1 分Tier标准 =====
Q1_TIER_STANDARDS = {
    1: {
        "name": "Tier 1: 数据基座",
        "min_lines": 80,
        "required_sections": [
            ("维度1：国内景气与通胀", ["CPI", "PPI", "PMI"]),
            ("维度2：信用与货币", ["M2", "社融"]),
            ("维度3：外部流动性", ["美联储", "美债"]),
            ("维度4：商品周期", ["LME铜", "原油", "商品"]),
            ("维度5：A股杠杆与情绪", ["融资余额", "涨停", "成交额"]),
            ("指数收盘数据", ["收盘", "上证", "沪深300", "创业板", "科创50"]),
        ],
        "forbidden_patterns": [
            (r"宏观数据详见前文", "禁止用'详见前文'替代数据基座"),
            (r"参考昨日报告", "禁止用'参考昨日'替代完整分析"),
        ],
    },
    2: {
        "name": "Tier 2: 五维框架融合分析",
        "min_lines": 80,
        "required_sections": [
            ("框架1：投资框架", ["安全边际", "行为信号"]),
            ("框架2：周期框架", ["技术方向", "资本方向", "四阶段"]),
            ("框架3：财报验证", ["营收", "利润", "现金流", "资本开支"]),
            ("框架4：历史类比", ["历史类比", "2015", "2021", "类比"]),
            ("框架5：宏观因子", ["Step 1", "数据时点", "传导", "领先性"]),
        ],
        "forbidden_patterns": [
            (r"参考Q1.*数据", "禁止用'参考Q1'替代框架分析"),
        ],
    },
    3: {
        "name": "Tier 3: V5.1审计增强",
        "min_lines": 40,
        "required_sections": [
            ("假设锚定表", ["假设锚定", "假设", "验证等级"]),
            ("敏感性分析", ["敏感性", "基准值", "向上偏差", "向下偏差"]),
            ("红队看空理由", ["红队", "看空", "反驳"]),
        ],
        "forbidden_patterns": [
            (r"假设锚定[\s\S]{0,50}PENDING", "假设锚定不能为PENDING"),
        ],
    },
    4: {
        "name": "Tier 4: 支撑/压力计算与方向预判",
        "min_lines": 60,
        "required_sections": [
            ("支撑/压力计算", ["支撑", "压力", "MA", "ATR", "斐波那契"]),
            ("指数方向预判", ["方向", "预判", "看多", "看空", "震荡"]),
            ("仓位建议", ["仓位", "建议", "配置"]),
        ],
        "forbidden_patterns": [
            (r"支撑\s*=\s*\d+[^\n]*未计算", "支撑压力必须展示计算过程"),
        ],
    },
}

# ===== Q1 完整报告标准 =====
Q1_FULL_STANDARD = {
    "name": "Q1 完整报告",
    "min_lines": 300,
    "required_sections": [],  # 由四个Tier合并
    "forbidden_patterns": [
        (r"宏观数据详见前文", "禁止用'详见前文'替代数据基座"),
        (r"参考昨日报告", "禁止用'参考昨日'替代完整分析"),
        (r"<audit_complete>[\s\S]*?完成承诺\s*:\s*PENDING", "完成承诺不能为PENDING"),
    ],
}

# 合并所有Tier的检查项作为完整报告检查
for tier_std in Q1_TIER_STANDARDS.values():
    Q1_FULL_STANDARD["required_sections"].extend(tier_std["required_sections"])

# ===== 其他Q阶段标准 =====
OTHER_STANDARDS = {
    "Q2": {
        "name": "Q2 板块分析",
        "min_lines": 200,
        "required_sections": [
            ("当日市场核心数据", ["当日市场", "涨跌幅"]),
            ("宏观评级承接", ["宏观评级"]),
            ("评分方法论", ["维度定义", "权重"]),
            ("排除规则", ["排除规则"]),
            ("评分可复现性", ["评分溯源", "公式"]),
            ("横向一致性检查", ["横向一致性"]),
            ("推荐排序", ["推荐排序"]),
            ("完成承诺", ["audit_complete"]),
        ],
        "forbidden_patterns": [
            (r"参考Q1", "禁止用'参考Q1'替代当日数据"),
            (r"综合分\s*=\s*\d+[^\n]*公式", "禁止不展示公式直接给分"),
        ],
    },
    "Q3": {
        "name": "Q3 个股筛选",
        "min_lines": 300,
        "required_sections": [
            ("宏观环境约束", ["宏观环境约束"]),
            ("板块状态", ["板块状态"]),
            ("候选池", ["候选池", "初筛"]),
            ("技术面门控", ["技术面门控"]),
            ("基本面硬门槛", ["基本面硬门槛"]),
            ("利润预测算式", ["利润预测", "="]),
            ("目标价算式", ["目标价", "="]),
            ("赔率算式", ["赔率", "="]),
            ("完成承诺", ["audit_complete"]),
        ],
        "forbidden_patterns": [
            (r"利润\s*[≈约大概]\s*\d", "利润预测禁止用约/大概，必须展示算式"),
            (r"收入\s*[≈约大概]\s*\d", "收入禁止用约/大概"),
        ],
    },
    "Q4": {
        "name": "Q4 风险审核",
        "min_lines": 200,
        "required_sections": [
            ("Stage 1 硬性淘汰", ["硬性淘汰", "ST"]),
            ("事实锚定", ["事实锚定"]),
            ("因果链审计", ["因果链"]),
            ("情景建模", ["情景建模", "乐观", "悲观"]),
            ("红队对抗", ["红队", "反驳"]),
            ("决策矩阵", ["决策矩阵"]),
            ("审核结论", ["审核结论"]),
            ("完成承诺", ["audit_complete"]),
        ],
        "forbidden_patterns": [
            (r"红队对抗[\s\S]{0,100}</audit_complete>", "红队对抗内容过少"),
        ],
    },
}


def get_standard(q_stage: str, tier: int | None = None) -> dict:
    """获取指定阶段和Tier的标准"""
    if q_stage == "Q1" and tier is not None:
        if tier in Q1_TIER_STANDARDS:
            return Q1_TIER_STANDARDS[tier]
        raise ValueError(f"Q1不支持Tier {tier}，可用: {list(Q1_TIER_STANDARDS.keys())}")
    if q_stage == "Q1":
        return Q1_FULL_STANDARD
    if q_stage in OTHER_STANDARDS:
        return OTHER_STANDARDS[q_stage]
    raise ValueError(f"未知的Q阶段: {q_stage}")


def check_section(text: str, section_name: str, keywords: list[str]) -> tuple[bool, str]:
    """检查某个章节是否存在（通过关键词判断）"""
    for kw in keywords:
        if kw in text:
            return True, f"[OK] {section_name}: 找到关键词 '{kw}'"
    return False, f"[FAIL] {section_name}: 未找到任何关键词 {keywords}"


def check_forbidden(text: str, patterns: list[tuple[str, str]]) -> list[tuple[bool, str]]:
    """检查禁止项"""
    results = []
    for pattern, reason in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            results.append((False, f"[BAN] 禁止项触发: {reason}"))
        else:
            results.append((True, f"[OK] 禁止项通过: {reason}"))
    return results


def check_data_compliance(text: str) -> tuple[bool, str]:
    """检查数据合规声明是否存在"""
    compliance_patterns = [
        r"数据合规|合规声明",
        r"数据来源|数据声明",
        r"免责声明|风险揭示|投资有风险",
        r"本报告仅供参考|不构成投资建议",
    ]
    for pattern in compliance_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return True, "[OK] 数据合规声明: 已找到"
    return False, "[FAIL] 数据合规声明: 未找到"


def check_execution_discipline(text: str) -> list[tuple[bool, str]]:
    """检查执行纪律证据（对所有Q阶段通用）"""
    checks = [
        (
            r"SearchWeb|FetchURL|联网查询|实时搜索|网络检索|web.search",
            "联网查询证据",
        ),
        (
            r"多轮复核|深度思考|sequentialthinking|多步推演|逐步验证|step.by.step",
            "多轮复核/深度思考证据",
        ),
        (
            r"分部输出|分步输出|阶段性输出|分阶段|分Tier|增量生成|tier\s*\d",
            "分部输出证据",
        ),
        (
            r"反向审核|红队|red.team|对抗性审查|对抗审核|质疑验证|red.team",
            "反向审核/红队证据",
        ),
    ]
    results = []
    for pattern, name in checks:
        if re.search(pattern, text, re.IGNORECASE):
            results.append((True, f"[OK] 执行纪律: 找到{name}"))
        else:
            results.append((False, f"[FAIL] 执行纪律: 缺失{name}"))
    return results


def run_quality_gate(q_stage: str, report_path: str, tier: int | None = None) -> dict:
    """运行指定Q阶段的质量门控（简化版：PASS/FAIL）"""
    std = get_standard(q_stage, tier)

    try:
        text = Path(report_path).read_text(encoding="utf-8")
    except Exception as e:
        return {"error": f"无法读取报告: {e}"}

    lines = text.split("\n")
    results = {
        "q_stage": q_stage,
        "tier": tier,
        "report": report_path,
        "total_lines": len(lines),
        "checks": {},
        "passed": True,
    }

    # 1. 行数检查（过程质量）
    if len(lines) < std["min_lines"]:
        results["checks"]["行数检查"] = {
            "passed": False,
            "detail": f"[FAIL] 总行数 {len(lines)} < 最低要求 {std['min_lines']}",
        }
        results["passed"] = False
    else:
        results["checks"]["行数检查"] = {
            "passed": True,
            "detail": f"[OK] 总行数 {len(lines)} >= {std['min_lines']}",
        }

    # 2. 必要章节检查（强制章节存在性）
    section_results = []
    all_sections_pass = True
    for section_name, keywords in std["required_sections"]:
        ok, msg = check_section(text, section_name, keywords)
        section_results.append((ok, msg))
        if not ok:
            all_sections_pass = False
            results["passed"] = False

    results["checks"]["必要章节"] = {
        "passed": all_sections_pass,
        "details": section_results,
    }

    # 3. 禁止项检查（禁止偷懒模式）
    forbidden_results = check_forbidden(text, std["forbidden_patterns"])
    all_forbidden_pass = all(r[0] for r in forbidden_results)
    if not all_forbidden_pass:
        results["passed"] = False

    results["checks"]["禁止项"] = {
        "passed": all_forbidden_pass,
        "details": forbidden_results,
    }

    # 4. 数据合规声明检查
    compliance_ok, compliance_msg = check_data_compliance(text)
    if not compliance_ok:
        results["passed"] = False
    results["checks"]["数据合规声明"] = {
        "passed": compliance_ok,
        "detail": compliance_msg,
    }

    # 5. 执行纪律检查（所有Q阶段通用）
    discipline_results = check_execution_discipline(text)
    all_discipline_pass = all(r[0] for r in discipline_results)
    if not all_discipline_pass:
        results["passed"] = False

    results["checks"]["执行纪律"] = {
        "passed": all_discipline_pass,
        "details": discipline_results,
    }

    return results


def print_report(results: dict):
    """打印质量门控报告（简化输出）"""
    if "error" in results:
        print(f"\n[ERROR] {results['error']}")
        return

    tier_label = f" [Tier {results['tier']}]" if results.get("tier") else ""
    print(f"\n{'='*60}")
    print(f"质量门控 [{results['q_stage']}]{tier_label}")
    print(f"{'='*60}")
    print(f"报告: {results['report']}")
    print(f"总行数: {results['total_lines']}")
    print()

    for check_name, check_result in results["checks"].items():
        icon = "[OK]" if check_result["passed"] else "[FAIL]"
        print(f"{icon} {check_name}")

        if "detail" in check_result:
            print(f"   {check_result['detail']}")
        if "details" in check_result:
            for ok, msg in check_result["details"]:
                status = "[OK]" if ok else "[FAIL]"
                print(f"   {status} {msg}")
        print()

    print("="*60)
    if results["passed"]:
        print("[PASS] 质量门控通过！可以继续下一Tier。")
    else:
        print("[FAIL] 质量门控未通过！当前Tier必须重写。")
    print("="*60)


def main():
    parser = argparse.ArgumentParser(description="报告生成后质量门控")
    parser.add_argument("--q-stage", required=True, choices=["Q1", "Q2", "Q3", "Q4"], help="Q阶段")
    parser.add_argument("--report", required=True, help="报告文件路径")
    parser.add_argument("--tier", type=int, choices=[1, 2, 3, 4], help="Q1分Tier检查（1-4）")
    parser.add_argument("--json", help="JSON格式输出路径")

    args = parser.parse_args()

    results = run_quality_gate(args.q_stage, args.report, args.tier)
    print_report(results)

    if args.json:
        Path(args.json).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    sys.exit(0 if results.get("passed", False) else 1)


if __name__ == "__main__":
    main()
