#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Report Quality Analyzer - 报告质量分析引擎
用途：自动分析金融分析报告的产出质量，基于近16日高质量报告提炼的标准

使用方法：
  python tools/quality_analyzer/report_quality_analyzer.py --file "报告路径.md" [--benchmark "基准报告路径.md"]
  python tools/quality_analyzer/report_quality_analyzer.py --dir "报告目录/" --pattern "*.md"

参考标准：
  - 质量巅峰：5/20 锂矿V4.6_FINAL（9轮迭代、9Agent三轮审查、Python验算）
  - 体系化巅峰：5/24 Q1-Q5流水线（双重审核闭环、20+项门控）

作者：Kimi Code CLI
日期：2026-05-30
"""

import argparse
import json
import os
import re
import sys
import yaml
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# 添加项目根目录到路径
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# 配置路径
CONFIG_PATH = Path(__file__).parent / "quality_config.yaml"
LOG_PATH = Path(__file__).parent / "quality_analysis_log.jsonl"


@dataclass
class CheckResult:
    """单项检查结果"""
    check_id: str
    name: str
    passed: bool
    score: float
    max_score: float
    severity: str
    evidence: str = ""
    suggestion: str = ""


@dataclass
class DimensionResult:
    """维度检查结果"""
    name: str
    weight: float
    score: float
    max_score: float
    checks: List[CheckResult] = field(default_factory=list)


@dataclass
class QualityReport:
    """完整质量报告"""
    file_path: str
    report_type: str
    total_score: float
    max_score: float
    quality_level: str
    dimensions: List[DimensionResult] = field(default_factory=list)
    fatal_issues: List[str] = field(default_factory=list)
    critical_issues: List[str] = field(default_factory=list)
    improvement_suggestions: List[str] = field(default_factory=list)
    benchmark_comparison: Dict = field(default_factory=dict)
    analysis_time: str = ""


def load_config() -> dict:
    """加载配置文件"""
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def log_event(event_type: str, data: dict):
    """记录事件到日志"""
    with open(LOG_PATH, 'a', encoding='utf-8') as f:
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "type": event_type,
            "data": data
        }
        f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')


def detect_report_type(content: str, config: dict) -> str:
    """自动识别报告类型"""
    for report_type, rules in config.get('report_types', {}).items():
        for pattern in rules.get('patterns', []):
            if pattern.lower() in content.lower():
                return report_type
    # 默认判断
    if '深度估值' in content or 'DCF' in content or '目标价' in content:
        return 'deep_valuation'
    return 'unknown'


def count_lines(content: str) -> int:
    """统计有效行数（排除空行）"""
    return len([line for line in content.split('\n') if line.strip()])


def count_tables(content: str) -> int:
    """统计Markdown表格数量"""
    # 匹配 | 列1 | 列2 | 格式的表格
    table_pattern = r'^\|.*\|.*\|$'
    lines = content.split('\n')
    table_count = 0
    in_table = False
    for line in lines:
        if re.match(table_pattern, line.strip()):
            if not in_table:
                table_count += 1
                in_table = True
        else:
            in_table = False
    return table_count


def extract_target_prices(content: str) -> Dict[str, float]:
    """提取报告中的目标价信息"""
    prices = {}
    # 匹配各种目标价格式
    patterns = [
        r'悲观.*目标价[:：]?\s*(\d+\.?\d*)',
        r'基准.*目标价[:：]?\s*(\d+\.?\d*)',
        r'乐观.*目标价[:：]?\s*(\d+\.?\d*)',
        r'目标价[:：]?\s*(\d+\.?\d*)',
        r'当前价[:：]?\s*(\d+\.?\d*)',
        r'收盘价[:：]?\s*(\d+\.?\d*)',
    ]
    for pattern in patterns:
        matches = re.findall(pattern, content)
        if matches:
            key = pattern.split('.*')[0].replace(r'[:：]?\s*', '').strip()
            prices[key] = float(matches[0])
    return prices


def check_pattern(content: str, pattern: str, min_count: int = 1) -> Tuple[bool, str]:
    """检查内容中是否包含指定模式"""
    matches = re.findall(pattern, content, re.MULTILINE | re.IGNORECASE)
    found = len(matches) >= min_count
    evidence = f"找到 {len(matches)} 处匹配" if matches else "未找到匹配"
    return found, evidence


def check_negative_income_tax(content: str) -> Tuple[bool, str, str]:
    """检查所得税为负是否被处理"""
    # 查找所得税为负的提及
    negative_tax_patterns = [
        r'所得税费用?\s*[:：=]?\s*-\d+\.?\d*',
        r'所得税费用?\s*<\s*0',
        r'递延所得税资产.*\d+\.?\d*亿',
        r'所得税[费]*.*(?:为负|负数|负值|负\s*\d+)',
    ]
    has_negative_tax = False
    for pattern in negative_tax_patterns:
        if re.search(pattern, content):
            has_negative_tax = True
            break
    
    if not has_negative_tax:
        return True, "未发现所得税异常", ""
    
    # 检查是否有正常化处理
    normalization_patterns = [
        r'正常化.*净利润|正常化.*利润|剔除非经常性|扣非净利润',
        r'递延所得税.*调整|所得税.*调整|正常化.*所得税',
    ]
    has_normalization = any(re.search(p, content) for p in normalization_patterns)
    
    if has_normalization:
        return True, "发现所得税异常并已正常化处理", ""
    else:
        return False, "发现所得税异常但未做正常化处理（致命缺陷）", \
               "立即计算正常化净利润 = 利润总额 × 75%，并重新进行估值"


def check_pessimistic_vs_current(content: str) -> Tuple[bool, str, str]:
    """检查悲观情景是否低于当前价"""
    prices = extract_target_prices(content)
    
    pessimistic = None
    current = None
    
    for key, value in prices.items():
        if '悲观' in key or ' pessimistic' in key.lower():
            pessimistic = value
        if '当前' in key or '收盘' in key or 'current' in key.lower():
            current = value
    
    if pessimistic is None or current is None:
        return True, "未能提取悲观目标价和当前价，跳过检查", ""
    
    if pessimistic < current:
        return True, f"悲观目标价({pessimistic}) < 当前价({current})，逻辑正确", ""
    else:
        return False, f"悲观目标价({pessimistic}) >= 当前价({current})，方法论矛盾", \
               "重新定义悲观情景，确保悲观假设严格低于当前市场定价"


def check_bps_source(content: str) -> Tuple[bool, str, str]:
    """检查BPS是否使用年报披露值而非推算值"""
    bps_patterns = [
        r'BPS[:：]?\s*(\d+\.?\d*)',
        r'每股净资产[:：]?\s*(\d+\.?\d*)',
    ]
    
    has_bps = False
    for pattern in bps_patterns:
        if re.search(pattern, content):
            has_bps = True
            break
    
    if not has_bps:
        return True, "报告未涉及BPS，跳过检查", ""
    
    # 检查是否有推算痕迹
    estimate_patterns = [
        r'BPS.*推算|每股净资产.*推算',
        r'股价.*PB.*=.*BPS|BPS.*=.*股价.*PB',
    ]
    has_estimate = any(re.search(p, content) for p in estimate_patterns)
    
    # 检查是否声明了年报来源
    source_patterns = [
        r'BPS.*年报|每股净资产.*年报|年报.*BPS|年报.*每股净资产',
        r'BPS.*披露|每股净资产.*披露',
    ]
    has_source = any(re.search(p, content) for p in source_patterns)
    
    if has_estimate and not has_source:
        return False, "BPS使用推算值，未声明年报披露来源", \
               "立即从年报原文获取BPS披露值，禁止使用股价/PB推算"
    
    return True, "BPS来源声明正确或未发现推算痕迹", ""


def check_cyclical_pe(content: str) -> Tuple[bool, str, str]:
    """检查周期股是否错误使用当期PE"""
    cyclical_keywords = ['锂', '水泥', '钢铁', '煤炭', '铜', '铝', '锌', '化工', '光伏', '航运']
    is_cyclical = any(kw in content for kw in cyclical_keywords)
    
    if not is_cyclical:
        return True, "非周期股，跳过周期PE检查", ""
    
    # 检查是否做了周期判断
    cycle_patterns = [
        r'周期.*位置|周期.*阶段|周期.*判断|周期.*顶部|周期.*底部',
        r'景气.*周期|行业.*周期|周期.*高位|周期.*低位',
        r'正常化.*PE|周期调整|CAPE|均值回归',
    ]
    has_cycle_analysis = any(re.search(p, content) for p in cycle_patterns)
    
    # 检查PE估值是否标注了周期调整
    pe_patterns = [
        r'PE[:：]?\s*(\d+\.?\d*)',
        r'市盈率[:：]?\s*(\d+\.?\d*)',
    ]
    pe_matches = []
    for pattern in pe_patterns:
        pe_matches.extend(re.findall(pattern, content))
    
    if pe_matches and not has_cycle_analysis:
        return False, f"周期股使用PE({pe_matches[0]}x)但未做周期位置判断", \
               "必须判断当前周期位置，周期高点应使用正常化盈利或PB-ROE法"
    
    return True, "周期股已做周期分析或未使用PE估值", ""


def run_dimension_checks(content: str, dimension_name: str, dimension_config: dict, report_type: str) -> DimensionResult:
    """运行某个维度的所有检查"""
    checks = []
    total_score = 0
    max_score = 0
    
    for check in dimension_config.get('checks', []):
        check_id = check.get('id', '')
        name = check.get('name', '')
        weight = check.get('weight', 1)
        severity = check.get('severity', 'warning')
        pattern = check.get('pattern', '')
        
        max_score += weight
        
        # 特殊检查逻辑
        passed = False
        evidence = ""
        suggestion = ""
        
        if check_id == 'S1_04':  # 总行数检查
            min_lines = check.get('min_lines', {}).get(report_type, 300)
            lines = count_lines(content)
            passed = lines >= min_lines
            evidence = f"总行数: {lines} (要求≥{min_lines})"
            if not passed:
                suggestion = f"报告总行数不足，当前{lines}行，要求至少{min_lines}行"
        
        elif check_id == 'S2_05':  # 表格数检查
            min_tables = check.get('min_tables', {}).get(report_type, 4)
            tables = count_tables(content)
            passed = tables >= min_tables
            evidence = f"表格数: {tables} (要求≥{min_tables})"
            if not passed:
                suggestion = f"数据表格不足，当前{tables}个，要求至少{min_tables}个"
        
        elif check_id == 'S2_07':  # 勾稽验证
            passed, evidence, suggestion = check_negative_income_tax(content)
        
        elif check_id == 'S3_04':  # 情景建模逻辑
            passed, evidence, suggestion = check_pessimistic_vs_current(content)
        
        elif check_id == 'S5_01':  # 悲观<当前<乐观
            passed, evidence, suggestion = check_pessimistic_vs_current(content)
        
        elif check_id == 'S6_01':  # 搜索次数
            search_patterns = [
                r'搜索次数[:：]?\s*(\d+)',
                r'(?:SearchWeb|search_counter).*?(\d+)',
            ]
            search_count = 0
            for sp in search_patterns:
                matches = re.findall(sp, content)
                if matches:
                    search_count = max(search_count, max(int(m) for m in matches))
            min_searches = check.get('min_searches', {}).get(report_type, 15)
            passed = search_count >= min_searches
            evidence = f"搜索次数: {search_count} (要求≥{min_searches})"
            if not passed:
                suggestion = f"搜索次数不足，当前{search_count}次，深度估值要求至少{min_searches}次"
        
        elif pattern:
            # 通用模式匹配
            passed, evidence = check_pattern(content, pattern)
            if not passed:
                suggestion = f"报告中未找到'{name}'相关内容，请补充"
        
        score = weight if passed else 0
        total_score += score
        
        checks.append(CheckResult(
            check_id=check_id,
            name=name,
            passed=passed,
            score=score,
            max_score=weight,
            severity=severity,
            evidence=evidence,
            suggestion=suggestion
        ))
    
    return DimensionResult(
        name=dimension_name,
        weight=dimension_config.get('weight', 0),
        score=total_score,
        max_score=max_score,
        checks=checks
    )


def check_fatal_defects(content: str, config: dict) -> List[str]:
    """检查致命缺陷"""
    fatal_issues = []
    
    for rule in config.get('fatal_rules', []):
        rule_name = rule.get('name', '')
        pattern = rule.get('pattern', '')
        condition = rule.get('condition', '')
        description = rule.get('description', '')
        
        if re.search(pattern, content, re.IGNORECASE):
            if condition == 'no_normalization':
                passed, _, _ = check_negative_income_tax(content)
                if not passed:
                    fatal_issues.append(f"[致命] {rule_name}: {description}")
            elif condition == 'pessimistic_gt_current':
                passed, _, _ = check_pessimistic_vs_current(content)
                if not passed:
                    fatal_issues.append(f"[致命] {rule_name}: {description}")
            elif condition == 'bps_estimate_without_verification':
                passed, _, _ = check_bps_source(content)
                if not passed:
                    fatal_issues.append(f"[致命] {rule_name}: {description}")
            elif condition == 'cyclical_pe_without_adjustment':
                passed, _, _ = check_cyclical_pe(content)
                if not passed:
                    fatal_issues.append(f"[致命] {rule_name}: {description}")
    
    return fatal_issues


def analyze_report(file_path: str, benchmark_path: Optional[str] = None) -> QualityReport:
    """分析单份报告的质量"""
    config = load_config()
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    report_type = detect_report_type(content, config)
    
    # 运行各维度检查
    dimensions = []
    total_score = 0
    total_max = 0
    
    for dim_name, dim_config in config.get('dimensions', {}).items():
        dim_result = run_dimension_checks(content, dim_name, dim_config, report_type)
        dimensions.append(dim_result)
        
        # 加权得分
        weight = dim_config.get('weight', 0)
        if dim_result.max_score > 0:
            dim_weighted_score = (dim_result.score / dim_result.max_score) * weight
            total_score += dim_weighted_score
            total_max += weight
    
    # 检查致命缺陷
    fatal_issues = check_fatal_defects(content, config)
    
    # 自动降级
    quality_level = "S"
    if fatal_issues:
        quality_level = "D"
    elif total_max > 0:
        score_pct = (total_score / total_max) * 100
        for level, rules in sorted(config.get('quality_levels', {}).items(), 
                                    key=lambda x: x[1].get('min_score', 0), reverse=True):
            if score_pct >= rules.get('min_score', 0):
                quality_level = level
                break
    
    # 收集改进建议
    suggestions = []
    for dim in dimensions:
        for check in dim.checks:
            if not check.passed and check.suggestion:
                suggestions.append(f"[{check.severity}] {check.name}: {check.suggestion}")
    
    # 收集关键问题
    critical_issues = [s for s in suggestions if '[fatal]' in s.lower() or '[critical]' in s.lower()]
    
    # 基准对比
    benchmark_comparison = {}
    if benchmark_path and os.path.exists(benchmark_path):
        with open(benchmark_path, 'r', encoding='utf-8') as f:
            benchmark_content = f.read()
        # 简化的基准对比：统计高质量特征的出现次数
        benchmark_comparison = {
            "benchmark_type": detect_report_type(benchmark_content, config),
            "benchmark_lines": count_lines(benchmark_content),
            "report_lines": count_lines(content),
            "line_ratio": count_lines(content) / max(count_lines(benchmark_content), 1),
            "benchmark_tables": count_tables(benchmark_content),
            "report_tables": count_tables(content),
        }
    
    report = QualityReport(
        file_path=file_path,
        report_type=report_type,
        total_score=round(total_score, 2),
        max_score=round(total_max, 2),
        quality_level=quality_level,
        dimensions=dimensions,
        fatal_issues=fatal_issues,
        critical_issues=critical_issues,
        improvement_suggestions=suggestions,
        benchmark_comparison=benchmark_comparison,
        analysis_time=datetime.now().isoformat()
    )
    
    # 记录日志
    log_event("quality_analysis", {
        "file": file_path,
        "type": report_type,
        "score": total_score,
        "level": quality_level,
        "fatal_count": len(fatal_issues)
    })
    
    return report


def format_quality_report(report: QualityReport) -> str:
    """格式化质量报告为Markdown"""
    score_pct = (report.total_score / report.max_score * 100) if report.max_score > 0 else 0
    
    lines = []
    lines.append("# 📊 报告质量分析报告")
    lines.append(f"\n**分析对象**: `{report.file_path}`")
    lines.append(f"**报告类型**: {report.report_type}")
    lines.append(f"**分析时间**: {report.analysis_time}")
    lines.append("")
    lines.append("---")
    lines.append("")
    
    # 总体评分
    level_emoji = {"S": "🥇", "A": "🥈", "B": "🥉", "C": "⚠️", "D": "❌"}
    emoji = level_emoji.get(report.quality_level, "❓")
    lines.append(f"## 总体评分: {emoji} {report.quality_level}级 ({score_pct:.1f}/100)")
    lines.append("")
    
    # 致命缺陷
    if report.fatal_issues:
        lines.append("### 🔴 致命缺陷（立即修正）")
        for issue in report.fatal_issues:
            lines.append(f"- {issue}")
        lines.append("")
    
    # 维度详情
    lines.append("## 各维度评分")
    lines.append("")
    
    dim_emoji = {
        "structural_integrity": "📐",
        "data_reproducibility": "🔢",
        "content_completeness": "📝",
        "data_compliance": "📋",
        "logic_consistency": "🧩",
        "audit_evidence": "🔍"
    }
    
    for dim in report.dimensions:
        dim_pct = (dim.score / dim.max_score * 100) if dim.max_score > 0 else 0
        emoji = dim_emoji.get(dim.name, "📊")
        lines.append(f"### {emoji} {dim.name} (权重{dim.weight}%) — {dim.score:.0f}/{dim.max_score:.0f} ({dim_pct:.0f}%)")
        lines.append("")
        
        for check in dim.checks:
            status = "✅" if check.passed else "❌"
            lines.append(f"{status} **{check.name}** ({check.score:.0f}/{check.max_score:.0f})")
            lines.append(f"   - 证据: {check.evidence}")
            if check.suggestion:
                lines.append(f"   - 💡 建议: {check.suggestion}")
        lines.append("")
    
    # 改进建议汇总
    if report.improvement_suggestions:
        lines.append("## 💡 改进建议汇总")
        lines.append("")
        for i, suggestion in enumerate(report.improvement_suggestions[:15], 1):  # 最多显示15条
            lines.append(f"{i}. {suggestion}")
        if len(report.improvement_suggestions) > 15:
            lines.append(f"... 还有 {len(report.improvement_suggestions) - 15} 条建议")
        lines.append("")
    
    # 基准对比
    if report.benchmark_comparison:
        bc = report.benchmark_comparison
        lines.append("## 📏 基准对比")
        lines.append("")
        lines.append(f"| 指标 | 本报告 | 基准报告 | 对比 |")
        lines.append(f"|:---|:---:|:---:|:---:|")
        lines.append(f"| 总行数 | {bc.get('report_lines', 'N/A')} | {bc.get('benchmark_lines', 'N/A')} | {bc.get('line_ratio', 0):.1f}x |")
        lines.append(f"| 表格数 | {bc.get('report_tables', 'N/A')} | {bc.get('benchmark_tables', 'N/A')} | - |")
        lines.append("")
    
    # 质量等级说明
    lines.append("## 📖 质量等级说明")
    lines.append("")
    lines.append("| 等级 | 分数 | 说明 | 使用建议 |")
    lines.append("|:---:|:---:|:---|:---|")
    lines.append("| S | ≥95 | 卓越，可直接用于投资决策 | 无需修改 |")
    lines.append("| A | ≥85 | 优秀，minor issues | 微调后使用 |")
    lines.append("| B | ≥70 | 合格，有明显缺陷 | 修正后使用 |")
    lines.append("| C | ≥50 | 不合格，重大缺陷 | 不可直接用于投资决策 |")
    lines.append("| D | <50 | 严重不合格，致命缺陷 | 完全不可采信 |")
    lines.append("")
    
    # 参考标准
    lines.append("## 🏆 参考标准")
    lines.append("")
    lines.append("本分析基于以下高质量报告提炼的标准：")
    lines.append("- **质量巅峰**: 5/20 锂矿V4.6_FINAL（9轮迭代、9Agent三轮审查、Python验算）")
    lines.append("- **体系化巅峰**: 5/24 Q1-Q5流水线（双重审核闭环、20+项门控）")
    lines.append("- **反面教材**: 5/29 盐湖/海螺深度估值（目标价虚高131%/33%）")
    lines.append("")
    
    lines.append("---")
    lines.append("\n*分析报告由 Report Quality Analyzer v1.0 自动生成*")
    
    return '\n'.join(lines)


def analyze_directory(dir_path: str, pattern: str = "*.md", output_dir: Optional[str] = None):
    """批量分析目录中的报告"""
    import glob
    
    files = glob.glob(os.path.join(dir_path, "**", pattern), recursive=True)
    
    if not files:
        print(f"未找到匹配的文件: {dir_path}/**/{pattern}")
        return
    
    print(f"找到 {len(files)} 个文件待分析")
    
    results = []
    for file_path in sorted(files):
        print(f"\n分析: {file_path}")
        try:
            report = analyze_report(file_path)
            results.append(report)
            
            # 保存单个报告
            if output_dir:
                os.makedirs(output_dir, exist_ok=True)
                output_file = os.path.join(output_dir, 
                    f"quality_{Path(file_path).stem}.md")
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(format_quality_report(report))
                print(f"  → 质量报告已保存: {output_file}")
        except Exception as e:
            print(f"  ❌ 分析失败: {e}")
    
    # 输出汇总表
    print("\n" + "="*80)
    print("📊 批量分析汇总")
    print("="*80)
    print(f"{'文件名':<50} {'类型':<15} {'等级':<5} {'分数':<8}")
    print("-"*80)
    for r in results:
        score_pct = (r.total_score / r.max_score * 100) if r.max_score > 0 else 0
        print(f"{Path(r.file_path).name:<50} {r.report_type:<15} {r.quality_level:<5} {score_pct:.1f}")
    print("="*80)
    
    # 统计
    level_counts = {}
    for r in results:
        level_counts[r.quality_level] = level_counts.get(r.quality_level, 0) + 1
    
    print("\n质量分布:")
    for level in ['S', 'A', 'B', 'C', 'D']:
        count = level_counts.get(level, 0)
        if count > 0:
            print(f"  {level}: {count}份")
    
    return results


def main():
    parser = argparse.ArgumentParser(description='报告质量分析引擎')
    parser.add_argument('--file', help='分析单个报告文件')
    parser.add_argument('--dir', help='批量分析目录')
    parser.add_argument('--pattern', default='*.md', help='文件匹配模式')
    parser.add_argument('--benchmark', help='基准报告路径（用于对比）')
    parser.add_argument('--output', '-o', help='输出目录')
    parser.add_argument('--json', action='store_true', help='输出JSON格式')
    
    args = parser.parse_args()
    
    if args.file:
        report = analyze_report(args.file, args.benchmark)
        
        if args.json:
            # 将dataclass转为dict输出
            import dataclasses
            def convert(obj):
                if isinstance(obj, list):
                    return [convert(i) for i in obj]
                elif isinstance(obj, dict):
                    return {k: convert(v) for k, v in obj.items()}
                elif hasattr(obj, '__dataclass_fields__'):
                    return {k: convert(v) for k, v in asdict(obj).items()}
                return obj
            print(json.dumps(convert(report), ensure_ascii=False, indent=2))
        else:
            print(format_quality_report(report))
            
            # 保存到文件
            if args.output:
                os.makedirs(args.output, exist_ok=True)
                output_file = os.path.join(args.output, 
                    f"quality_{Path(args.file).stem}.md")
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(format_quality_report(report))
                print(f"\n质量报告已保存: {output_file}")
    
    elif args.dir:
        analyze_directory(args.dir, args.pattern, args.output)
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
