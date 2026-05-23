#!/usr/bin/env python3
"""
Pipeline Quality Gate — 过程质量与执行纪律门控
===============================================
聚焦"过程对不对"和"纪律有没有"，不检查"数据对不对"。

核心原则:
    - 不检查数据新鲜度、宏观年份等"数据正确性"（由数据管道负责）
    - 重点检查过程质量：计算审计、双向校验、跨报告一致性
    - 重点检查执行纪律：联网证据、多轮复核、分部输出、反向审核
    - 检查JSON产物完整性

用法:
    # 全自动模式：自动发现当日全部报告并运行所有检查
    python tools/pipeline_quality_gate.py --date 2026-05-23

    # 检查特定日期
    python tools/pipeline_quality_gate.py --date 2026-05-23 --output audit_result.json

    # 强制重新运行（即使报告已被标记为DISCARDED）
    python tools/pipeline_quality_gate.py --date 2026-05-23 --force

检查项:
    1. CalculationAuditLog     — 计算审计日志存在性检查（Q3）
    2. BidirectionalVerifier   — 报告↔JSON双向校验（所有阶段）
    3. CrossReportAlignmentGate— 跨报告一致性（Q5完成后）
    4. ExecutionDiscipline     — 执行纪律检查（联网/复核/分部/反向审核）
    5. JSONCompleteness        — JSON产物关键字段完整性

返回码:
    0 = 全部通过（无P0，无P1失败）
    1 = 存在P0失败（禁止交付）
    2 = 存在P1失败（警告但可交付）
    3 = 运行时异常
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

# 将项目根目录加入路径，以便导入tools下的模块
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tools.product_bidirectional_verifier import BidirectionalVerifier
from tools.cross_report_alignment_gate import CrossReportAlignmentGate, AlignmentResult


# ==================== 路径配置 ====================
REPORT_DIR = PROJECT_ROOT / "报告"
SUMMARY_DIR = PROJECT_ROOT / "data" / "summary"
TOOLS_DIR = PROJECT_ROOT / "tools"

# 各阶段报告文件名匹配模式（按优先级，第一个匹配到的为准）
STAGE_REPORT_PATTERNS = {
    "Q1": ["指数方向预测_*五维融合深度分析.md", "指数方向预测_*.md"],
    "Q2": ["板块分析_*五维评分.md", "板块分析_*.md"],
    "Q3": ["个股深度筛选与推荐_*.md"],
    "Q4": ["个股风险审核报告_*.md"],
}

# JSON产物匹配模式
STAGE_JSON_PATTERNS = {
    "Q1": "q1_output_{date}.json",
    "Q2": "q2_output_{date}.json",
    "Q3": "q3_output_{date}*.json",   # 可能带股票名后缀
    "Q4": "q4_output_{date}.json",
}

# 各阶段JSON必须包含的关键字段
STAGE_JSON_REQUIRED_FIELDS = {
    "Q1": [
        ("position_coefficient", "仓位系数"),
        ("macro_rating", "宏观评级"),
        ("macro_probability", "概率分布"),
    ],
    "Q2": [
        ("top_sector", "首选板块"),
        ("sector_ranking", "板块排名"),
    ],
    "Q3": [
        ("valuation", "估值信息"),
        ("recommendation", "推荐建议"),
    ],
    "Q4": [
        ("audit_tier", "审核等级"),
        ("model_audit_result", "模型审核结果"),
    ],
    "Q5": [
        ("backtest_result", "回测结果"),
        ("final_decision", "最终决策"),
    ],
}

# 执行纪律关键词映射
DISCIPLINE_EVIDENCE_KEYWORDS = {
    "web_search": {
        "name": "联网查询证据",
        "keywords": [
            "联网搜索", "SearchWeb", "搜索验证", "L2搜索", "L3验证",
            "搜索次数", "web_searches", "联网查询", "交叉验证",
        ],
        "severity": "P1",
        "description": "报告中应包含联网搜索证据（如SearchWeb调用记录、搜索次数统计等）",
    },
    "multi_round_review": {
        "name": "多轮复核证据",
        "keywords": [
            "多轮复核", "RALPH", "Round 1", "Round 2", "Round 3",
            "迭代", "复核", "review", "round", "多轮",
        ],
        "severity": "P1",
        "description": "报告中应包含多轮复核证据（如RALPH迭代、Round标记等）",
    },
    "sectional_output": {
        "name": "分部输出证据",
        "keywords": [
            "Step 0", "Step 1", "Step 2", "Step 3", "Step 4",
            "Step 5", "Step 6", "Step 7", "Step 8", "Step 9",
            "分部输出", "sectional", "Step 5.1", "量化交易",
        ],
        "severity": "P1",
        "description": "报告中应包含分部/分步骤结构证据（如Step 0-9标记、Step 5.1量化交易体系等）",
    },
    "reverse_audit": {
        "name": "反向审核证据",
        "keywords": [
            "反向审核", "反向审计", "Fresh Context", "红队",
            "red team", "独立审查", "逆向审核", "audit_complete",
        ],
        "severity": "P1",
        "description": "报告中应包含反向审核/红队审查证据（如Fresh Context、红队质疑、audit_complete标记等）",
    },
}


# ==================== 数据类定义 ====================

@dataclass
class StageCheckResult:
    """单个阶段的检查结果。"""
    stage: str
    report_path: Optional[str] = None
    json_path: Optional[str] = None
    calc_audit: Optional[dict] = None          # Q3独有
    bidirectional: Optional[dict] = None
    discipline: Optional[dict] = None          # 执行纪律检查
    json_completeness: Optional[dict] = None   # JSON完整性
    passed: bool = True
    p0_issues: list[str] = field(default_factory=list)
    p1_issues: list[str] = field(default_factory=list)


@dataclass
class PipelineQualityResult:
    """整条流水线的质量检查结果。"""
    date: str
    timestamp: str
    overall_passed: bool = True
    block_delivery: bool = False
    stage_results: list[StageCheckResult] = field(default_factory=list)
    cross_alignment: Optional[dict] = None
    summary: dict = field(default_factory=dict)


# ==================== 文件发现 ====================

def find_report(date_str: str, stage: str) -> Optional[Path]:
    """查找指定日期和阶段的报告文件。"""
    date_dir = REPORT_DIR / date_str
    if not date_dir.exists():
        return None
    for pattern in STAGE_REPORT_PATTERNS.get(stage, []):
        matches = list(date_dir.glob(pattern))
        if matches:
            # 优先返回不含"_v"后缀的主版本
            non_versioned = [m for m in matches if "_v" not in m.name and "_V" not in m.name]
            return non_versioned[0] if non_versioned else matches[0]
    return None


def find_json(date_str: str, stage: str) -> Optional[Path]:
    """查找指定日期和阶段的JSON产物。"""
    pattern = STAGE_JSON_PATTERNS.get(stage, "").format(date=date_str)
    if not pattern:
        return None
    matches = list(SUMMARY_DIR.glob(pattern))
    if matches:
        # 优先返回不含"_v"后缀的主版本
        non_versioned = [m for m in matches if "_v" not in m.name and "_V" not in m.name]
        return non_versioned[0] if non_versioned else matches[0]
    return None


def discover_stages(date_str: str) -> dict[str, tuple[Optional[Path], Optional[Path]]]:
    """发现指定日期下所有已生成的阶段产物。
    
    返回: {stage: (report_path, json_path), ...}
    """
    discovered = {}
    for stage in ["Q1", "Q2", "Q3", "Q4", "Q5"]:
        report = find_report(date_str, stage)
        json_file = find_json(date_str, stage)
        if report or json_file:
            discovered[stage] = (report, json_file)
    return discovered


# ==================== 单项检查封装 ====================

def check_calculation_audit(date_str: str, stock_name_hint: str = "") -> dict:
    """检查Q3是否有计算审计日志产物。
    
    注意：这是检查计算审计日志文件的存在性，
    实际的CalculationAuditLog应在Q3 Agent计算过程中嵌入使用。
    """
    # 查找可能的计算审计日志
    audit_patterns = [
        f"calculation_audit_{date_str}*.yaml",
        f"calculation_audit_{date_str}*.json",
        f"data/summary/*{date_str}*calc*.yaml",
    ]
    found = []
    for pattern in audit_patterns:
        found.extend(PROJECT_ROOT.glob(pattern))
        found.extend(SUMMARY_DIR.glob(pattern))
    
    # 同时检查Q3报告中是否有calculation_audit_log字样
    q3_report = find_report(date_str, "Q3")
    has_inline_log = False
    if q3_report:
        text = q3_report.read_text(encoding="utf-8")
        has_inline_log = "calculation_audit_log" in text.lower() or "审计日志" in text
    
    passed = len(found) > 0 or has_inline_log
    return {
        "passed": passed,
        "audit_files_found": [str(f.relative_to(PROJECT_ROOT)) for f in found],
        "has_inline_log": has_inline_log,
        "message": "计算审计日志检查通过" if passed else 
                   "警告：未找到Q3计算审计日志（calculation_audit_log.yaml/json或报告内嵌）",
    }


def check_bidirectional(report_path: Path, json_path: Path, stage: str) -> dict:
    """运行报告↔JSON双向校验。"""
    verifier = BidirectionalVerifier()
    result = verifier.verify(str(report_path), str(json_path), stage=stage)
    return {
        "passed": result.get("passed", True),
        "diffs": result.get("diffs", []),
        "summary": result.get("summary", {}),
    }


def check_cross_alignment(date_str: str) -> dict:
    """运行跨报告一致性检查。"""
    gate = CrossReportAlignmentGate()
    result = gate.check_alignment(str(PROJECT_ROOT), date_str)
    summary = result.get("summary", {})
    return {
        "passed": result.get("passed", True),
        "rules_checked": summary.get("rules_checked", 0),
        "rules_passed": summary.get("rules_passed", 0),
        "p0_failed": summary.get("p0_failed", 0),
        "p1_failed": summary.get("p1_failed", 0),
        "diffs": [
            {
                "rule": d.get("rule_name", "unknown"),
                "severity": d.get("severity", "P1"),
                "passed": d.get("passed", True),
                "message": d.get("message", ""),
                "warning": d.get("warning", False),
            }
            for d in result.get("diffs", [])
        ],
    }


def check_execution_discipline(report_path: Path) -> dict:
    """检查报告中的执行纪律证据。
    
    检查四项执行纪律证据：
    1. 联网查询证据
    2. 多轮复核证据
    3. 分部输出证据
    4. 反向审核证据
    """
    text = report_path.read_text(encoding="utf-8")
    results = {}
    all_passed = True
    missing_items = []

    for key, config in DISCIPLINE_EVIDENCE_KEYWORDS.items():
        found = any(kw in text for kw in config["keywords"])
        results[key] = {
            "name": config["name"],
            "found": found,
            "severity": config["severity"],
            "description": config["description"],
        }
        if not found:
            all_passed = False
            missing_items.append(config["name"])

    return {
        "passed": all_passed,
        "missing": missing_items,
        "details": results,
        "message": "执行纪律检查通过" if all_passed else f"缺少执行纪律证据: {', '.join(missing_items)}",
    }


def check_json_completeness(json_path: Path, stage: str) -> dict:
    """检查JSON产物关键字段完整性。"""
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        return {
            "passed": False,
            "missing_fields": [],
            "message": f"JSON解析失败: {e}",
        }

    required = STAGE_JSON_REQUIRED_FIELDS.get(stage, [])
    missing = []

    def _has_field(obj: Any, field: str) -> bool:
        """检查对象是否包含指定字段（支持点分隔嵌套路径）。"""
        parts = field.split(".")
        current: Any = obj
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return False
        return True

    for field_path, field_desc in required:
        if not _has_field(data, field_path):
            missing.append(f"{field_desc}({field_path})")

    passed = len(missing) == 0
    return {
        "passed": passed,
        "missing_fields": missing,
        "checked_fields": [f[0] for f in required],
        "message": "JSON关键字段完整" if passed else f"缺少关键字段: {', '.join(missing)}",
    }


# ==================== 主检查流程 ====================

def run_pipeline_gate(date_str: str, force: bool = False) -> PipelineQualityResult:
    """运行完整的流水线质量门控。"""
    result = PipelineQualityResult(
        date=date_str,
        timestamp=datetime.now().isoformat(),
    )
    
    print(f"\n{'='*60}")
    print(f"Pipeline Quality Gate — 日期: {date_str}")
    print(f"  聚焦: 过程质量 + 执行纪律 + JSON完整性")
    print(f"  排除: 数据正确性检查（由数据管道负责）")
    print(f"{'='*60}\n")
    
    # Step 0: 发现产物
    discovered = discover_stages(date_str)
    if not discovered:
        print(f"[FAIL] 未找到 {date_str} 的任何报告或产物")
        result.overall_passed = False
        result.block_delivery = True
        return result
    
    print(f"[INFO] 已发现阶段: {', '.join(discovered.keys())}\n")
    
    # 按阶段顺序依次检查
    for stage in ["Q1", "Q2", "Q3", "Q4", "Q5"]:
        if stage not in discovered:
            continue
        
        report_path, json_path = discovered[stage]
        stage_result = StageCheckResult(stage=stage)
        
        print(f"\n{'-'*50}")
        print(f"[CHECK] 检查阶段: {stage}")
        if report_path:
            print(f"   报告: {report_path.name}")
            stage_result.report_path = str(report_path.relative_to(PROJECT_ROOT))
        if json_path:
            print(f"   JSON: {json_path.name}")
            stage_result.json_path = str(json_path.relative_to(PROJECT_ROOT))
        
        # --- 检查1: 执行纪律（报告存在时检查） ---
        if report_path:
            print(f"\n   [1/4] 执行纪律检查...")
            try:
                disc_res = check_execution_discipline(report_path)
                stage_result.discipline = disc_res
                if not disc_res["passed"]:
                    for missing in disc_res.get("missing", []):
                        stage_result.p1_issues.append(f"[执行纪律] 缺少: {missing}")
                
                status = "[PASS] 通过" if disc_res["passed"] else f"[WARN] 缺少{len(disc_res.get('missing', []))}项"
                print(f"       {status} — {disc_res['message']}")
                for key, detail in disc_res.get("details", {}).items():
                    icon = "[PASS]" if detail["found"] else "[WARN]"
                    print(f"       {icon} {detail['name']}: {'已找到' if detail['found'] else '未找到'}")
            except Exception as e:
                print(f"       [WARN] 运行异常: {e}")
                stage_result.p1_issues.append(f"[执行纪律] 运行异常: {e}")
        
        # --- 检查2: JSON产物完整性（JSON存在时检查） ---
        if json_path:
            print(f"\n   [2/4] JSON产物完整性检查...")
            try:
                comp_res = check_json_completeness(json_path, stage)
                stage_result.json_completeness = comp_res
                if not comp_res["passed"]:
                    stage_result.passed = False
                    for mf in comp_res.get("missing_fields", []):
                        stage_result.p0_issues.append(f"[JSON完整] 缺少字段: {mf}")
                
                status = "[PASS] 通过" if comp_res["passed"] else f"[FAIL] 缺少{len(comp_res.get('missing_fields', []))}个字段"
                print(f"       {status} — {comp_res['message']}")
            except Exception as e:
                print(f"       [WARN] 运行异常: {e}")
                stage_result.p1_issues.append(f"[JSON完整] 运行异常: {e}")
        elif stage in ["Q1", "Q2", "Q3", "Q4", "Q5"]:
            # JSON产物缺失，根据阶段决定严重程度
            if stage in ["Q3", "Q4", "Q5"]:
                stage_result.p1_issues.append(f"[JSON完整] 未找到{stage} JSON产物")
                print(f"       [WARN] 未找到{stage} JSON产物")
        
        # --- 检查3: 计算审计日志（仅Q3） ---
        if stage == "Q3":
            print(f"\n   [3/4] 计算审计日志检查...")
            try:
                calc_res = check_calculation_audit(date_str)
                stage_result.calc_audit = calc_res
                if not calc_res["passed"]:
                    stage_result.p1_issues.append(f"[计算审计] {calc_res['message']}")
                
                status = "[PASS] 通过" if calc_res["passed"] else "[WARN] 警告"
                print(f"       {status} — {calc_res['message']}")
            except Exception as e:
                print(f"       [WARN] 运行异常: {e}")
                stage_result.p1_issues.append(f"[计算审计] 运行异常: {e}")
        
        # --- 检查4: 双向校验（报告+JSON都存在的阶段） ---
        if report_path and json_path:
            print(f"\n   [4/4] 报告<->JSON双向校验...")
            try:
                bi_res = check_bidirectional(report_path, json_path, stage)
                stage_result.bidirectional = bi_res
                if not bi_res["passed"]:
                    stage_result.passed = False
                    for mm in bi_res.get("mismatches", []):
                        sev = mm.get("severity", "P1")
                        msg = f"[{stage}] {mm.get('field', 'unknown')}: 报告={mm.get('report_value', '?')} vs JSON={mm.get('json_value', '?')}"
                        if sev == "P0":
                            stage_result.p0_issues.append(f"[双向校验] {msg}")
                        else:
                            stage_result.p1_issues.append(f"[双向校验] {msg}")
                
                diffs = bi_res.get("diffs", [])
                summary = bi_res.get("summary", {})
                status = "[PASS] 通过" if bi_res["passed"] else f"[FAIL] 发现{len(diffs)}处不一致"
                print(f"       {status} (JSON数值:{summary.get('json_numeric_count',0)}, 报告数值:{summary.get('report_numeric_count',0)})")
                for mm in diffs[:5]:  # 最多显示5个
                    print(f"       [P0] [{mm.get('direction', 'diff')}] {mm.get('field_path', '?')}: "
                          f"JSON={mm.get('json_value', '?')} vs 报告={mm.get('report_value', '?')}")
                if len(diffs) > 5:
                    print(f"       ... 还有{len(diffs) - 5}处不一致")
            except Exception as e:
                print(f"       [WARN] 运行异常: {e}")
                stage_result.p1_issues.append(f"[双向校验] 运行异常: {e}")
        elif report_path and not json_path:
            print(f"\n   [4/4] 报告<->JSON双向校验: [SKIP] 跳过（未找到JSON产物）")
        
        result.stage_results.append(stage_result)
    
    # --- 检查5: 跨报告一致性（Q5完成后或有Q1+Q2+Q3时） ---
    has_q1 = "Q1" in discovered
    has_q5 = "Q5" in discovered
    if has_q5 or (has_q1 and len(discovered) >= 3):
        print(f"\n{'-'*50}")
        print(f"[CHECK] [5/5] 跨报告一致性检查...")
        try:
            align_res = check_cross_alignment(date_str)
            result.cross_alignment = align_res
            if not align_res["passed"]:
                result.overall_passed = False
            
            status = "[PASS] 通过" if align_res["passed"] else "[FAIL] 失败"
            print(f"       {status} (通过{align_res['rules_passed']}/{align_res['rules_checked']}条规则)")
            for d in align_res.get("diffs", []):
                if not d["passed"]:
                    icon = "[P0]" if d["severity"] == "P0" else "[P1]"
                    print(f"       {icon} [{d['severity']}] {d['rule']}: {d['message']}")
                    # 将跨报告问题也汇总到对应阶段
                    if d["severity"] == "P0":
                        for sr in result.stage_results:
                            if sr.stage in ["Q1", "Q2", "Q3", "Q5"]:
                                sr.p0_issues.append(f"[跨报告] {d['rule']}: {d['message']}")
                    else:
                        for sr in result.stage_results:
                            if sr.stage in ["Q1", "Q2", "Q3", "Q5"]:
                                sr.p1_issues.append(f"[跨报告] {d['rule']}: {d['message']}")
        except Exception as e:
            print(f"       [WARN] 运行异常: {e}")
            for sr in result.stage_results:
                sr.p1_issues.append(f"[跨报告] 运行异常: {e}")
    else:
        print(f"\n{'-'*50}")
        print(f"[CHECK] [5/5] 跨报告一致性检查: [SKIP] 跳过（Q5未完成，且阶段不足3个）")
    
    # ==================== 汇总 ====================
    total_p0 = sum(len(sr.p0_issues) for sr in result.stage_results)
    total_p1 = sum(len(sr.p1_issues) for sr in result.stage_results)
    
    result.overall_passed = (total_p0 == 0) and (total_p1 == 0)
    result.block_delivery = total_p0 > 0
    
    result.summary = {
        "stages_checked": len(result.stage_results),
        "total_p0_issues": total_p0,
        "total_p1_issues": total_p1,
        "delivery_status": "BLOCKED" if total_p0 > 0 else ("WARNING" if total_p1 > 0 else "PASS"),
        "stages_with_p0": [sr.stage for sr in result.stage_results if sr.p0_issues],
        "stages_with_p1": [sr.stage for sr in result.stage_results if sr.p1_issues],
        "check_categories": {
            "process_quality": ["calculation_audit", "bidirectional_verification", "cross_report_alignment"],
            "execution_discipline": ["web_search", "multi_round_review", "sectional_output", "reverse_audit"],
            "json_completeness": [f"{s}_required_fields" for s in discovered.keys()],
        },
    }
    
    # 打印汇总
    print(f"\n{'='*60}")
    print(f"[SUMMARY] 汇总结果")
    print(f"{'='*60}")
    print(f"   检查阶段数: {len(result.stage_results)}")
    print(f"   P0问题总数: {total_p0}")
    print(f"   P1问题总数: {total_p1}")
    
    if total_p0 > 0:
        print(f"\n   [P0] P0问题（禁止交付）:")
        for sr in result.stage_results:
            for issue in sr.p0_issues:
                print(f"      [{sr.stage}] {issue}")
    
    if total_p1 > 0:
        print(f"\n   [P1] P1问题（警告）:")
        for sr in result.stage_results:
            for issue in sr.p1_issues:
                print(f"      [{sr.stage}] {issue}")
    
    status_icon = "[P0] BLOCKED" if total_p0 > 0 else ("[P1] WARNING" if total_p1 > 0 else "[PASS] PASS")
    print(f"\n   交付状态: {status_icon}")
    print(f"{'='*60}\n")
    
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Pipeline Quality Gate — 过程质量与执行纪律门控",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python tools/pipeline_quality_gate.py --date 2026-05-23
  python tools/pipeline_quality_gate.py --date 2026-05-23 --output result.json
        """
    )
    parser.add_argument("--date", required=True, help="报告日期，如 2026-05-23")
    parser.add_argument("--output", type=str, help="输出JSON结果文件路径")
    parser.add_argument("--force", action="store_true", help="强制重新运行，即使报告已被标记为DISCARDED")
    args = parser.parse_args()
    
    try:
        result = run_pipeline_gate(args.date, force=args.force)
        
        # 输出JSON
        if args.output:
            output_path = Path(args.output)
            output_path.write_text(
                json.dumps(asdict(result), ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            print(f"[SAVE] 结果已保存: {output_path}")
        
        # 返回码
        total_p0 = result.summary.get("total_p0_issues", 0)
        total_p1 = result.summary.get("total_p1_issues", 0)
        if total_p0 > 0:
            sys.exit(1)
        elif total_p1 > 0:
            sys.exit(2)
        else:
            sys.exit(0)
            
    except Exception as e:
        print(f"\n[ERROR] 流水线质量门控运行异常: {e}")
        traceback.print_exc()
        sys.exit(3)


if __name__ == "__main__":
    main()
