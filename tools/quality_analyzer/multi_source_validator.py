#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Multi-Source Validator - P1 多源交叉验证脚本
用途：自动对比多个数据源对同一财务指标的数值，标记差异和异常

核心功能：
1. 输入多个数据源的关键指标数值
2. 自动计算差异率和一致性评分
3. 标记差异>5%的警告和>10%的错误
4. 输出交叉验证报告

使用方法：
  # 方式1：命令行输入
  python tools/quality_analyzer/multi_source_validator.py \
    --indicator "净利润" \
    --source "年报" 84.76 \
    --source "Wind" 65.0 \
    --source "同花顺" 84.76

  # 方式2：JSON文件批量输入
  python tools/quality_analyzer/multi_source_validator.py --json data_sources.json

  # 方式3：从报告文件中自动提取
  python tools/quality_analyzer/multi_source_validator.py --extract "报告.md"

作者：Kimi Code CLI
日期：2026-05-30
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# 日志路径
LOG_PATH = Path(__file__).parent / "multi_source_validation_log.jsonl"


@dataclass
class SourceValue:
    """单个数据源的值"""
    source_name: str
    value: float
    timestamp: str = ""
    url: str = ""
    confidence: str = "medium"  # high/medium/low


@dataclass
class ValidationResult:
    """单个指标的验证结果"""
    indicator: str
    sources: List[SourceValue]
    mean_value: float
    median_value: float
    std_dev: float
    cv: float  # 变异系数
    max_diff_pct: float
    consistency_score: float  # 0-100
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    recommendation: str = ""


@dataclass
class ValidationReport:
    """完整验证报告"""
    report_title: str
    validation_time: str
    results: List[ValidationResult]
    overall_score: float
    overall_status: str
    summary: Dict = field(default_factory=dict)


def log_event(event_type: str, data: dict):
    """记录事件到日志"""
    with open(LOG_PATH, 'a', encoding='utf-8') as f:
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "type": event_type,
            "data": data
        }
        f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')


def parse_value(value_str: str) -> float:
    """解析数值字符串"""
    # 处理"84.76亿"、"-17.54亿"、"1,234.56"等格式
    value_str = str(value_str).strip()
    value_str = value_str.replace(',', '')
    
    # 提取数值部分
    match = re.search(r'(-?\d+\.?\d*)', value_str)
    if not match:
        raise ValueError(f"无法解析数值: {value_str}")
    
    num = float(match.group(1))
    
    # 处理单位
    if '万亿' in value_str:
        num *= 1e12
    elif '亿' in value_str:
        num *= 1e8
    elif '万' in value_str:
        num *= 1e4
    elif '千' in value_str:
        num *= 1e3
    
    return num


def validate_indicator(indicator: str, sources: List[SourceValue]) -> ValidationResult:
    """验证单个指标的多源一致性"""
    if len(sources) < 2:
        return ValidationResult(
            indicator=indicator,
            sources=sources,
            mean_value=sources[0].value if sources else 0,
            median_value=sources[0].value if sources else 0,
            std_dev=0,
            cv=0,
            max_diff_pct=0,
            consistency_score=100,
            recommendation="单一来源，无法交叉验证，建议至少获取2个独立来源"
        )
    
    values = [s.value for s in sources]
    mean_val = sum(values) / len(values)
    median_val = sorted(values)[len(values) // 2]
    
    # 标准差
    if len(values) > 1:
        variance = sum((v - mean_val) ** 2 for v in values) / len(values)
        std_dev = variance ** 0.5
    else:
        std_dev = 0
    
    # 变异系数
    cv = (std_dev / abs(mean_val) * 100) if mean_val != 0 else 0
    
    # 最大差异率（以中位数为基准）
    if median_val != 0:
        max_diff = max(abs(v - median_val) / abs(median_val) * 100 for v in values)
    else:
        max_diff = max(abs(v - median_val) for v in values)
    
    # 一致性评分（100 - 最大差异率*2，但不低于0）
    consistency_score = max(0, 100 - max_diff * 2)
    
    # 警告和错误
    warnings = []
    errors = []
    
    if max_diff > 5:
        warnings.append(f"最大差异率{max_diff:.1f}%超过5%警告线")
    if max_diff > 10:
        errors.append(f"最大差异率{max_diff:.1f}%超过10%错误线，数据不可信")
    if cv > 10:
        warnings.append(f"变异系数{cv:.1f}%过高，数据源离散度大")
    if len(sources) == 2:
        warnings.append("仅2个数据源，交叉验证能力有限，建议至少3个")
    
    # 找出异常值
    for s in sources:
        if median_val != 0 and abs(s.value - median_val) / abs(median_val) > 0.1:
            errors.append(f"来源'{s.source_name}'的值{s.value}与中间值{median_val}偏差>{10}%")
    
    # 推荐
    if errors:
        recommendation = f"数据严重不一致，必须停止分析，优先核实'{indicator}'的准确数值。建议以年报/交易所公告为最高优先级。"
    elif warnings:
        recommendation = f"数据存在差异，建议进一步核实。优先采用高置信度来源（年报>Wind>券商研报>网络搜索）。"
    else:
        recommendation = "多源数据一致性好，可继续使用。"
    
    return ValidationResult(
        indicator=indicator,
        sources=sources,
        mean_value=round(mean_val, 4),
        median_value=round(median_val, 4),
        std_dev=round(std_dev, 4),
        cv=round(cv, 2),
        max_diff_pct=round(max_diff, 2),
        consistency_score=round(consistency_score, 1),
        warnings=warnings,
        errors=errors,
        recommendation=recommendation
    )


def format_validation_result(result: ValidationResult) -> str:
    """格式化单个验证结果为文本"""
    lines = []
    
    status_emoji = "✅" if not result.errors else "❌"
    if result.warnings and not result.errors:
        status_emoji = "⚠️"
    
    lines.append(f"\n{'='*60}")
    lines.append(f"{status_emoji} 指标: {result.indicator}")
    lines.append(f"{'='*60}")
    
    # 各来源数值
    lines.append("\n【各来源数值】")
    for s in result.sources:
        diff_from_median = 0
        if result.median_value != 0:
            diff_from_median = (s.value - result.median_value) / abs(result.median_value) * 100
        
        conf_emoji = {"high": "🔒", "medium": "🔓", "low": "⚠️"}.get(s.confidence, "❓")
        lines.append(f"  {conf_emoji} {s.source_name}: {s.value} (偏离中位数: {diff_from_median:+.1f}%)")
    
    # 统计摘要
    lines.append("\n【统计摘要】")
    lines.append(f"  平均值: {result.mean_value}")
    lines.append(f"  中位数: {result.median_value}")
    lines.append(f"  标准差: {result.std_dev}")
    lines.append(f"  变异系数(CV): {result.cv}%")
    lines.append(f"  最大差异率: {result.max_diff_pct}%")
    lines.append(f"  一致性评分: {result.consistency_score}/100")
    
    # 警告和错误
    if result.warnings:
        lines.append("\n⚠️ 警告:")
        for w in result.warnings:
            lines.append(f"  - {w}")
    
    if result.errors:
        lines.append("\n❌ 错误:")
        for e in result.errors:
            lines.append(f"  - {e}")
    
    lines.append(f"\n💡 建议: {result.recommendation}")
    
    return '\n'.join(lines)


def extract_indicators_from_report(file_path: str) -> Dict[str, List[SourceValue]]:
    """从报告文件中自动提取关键指标和来源"""
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    indicators = {}
    
    # 常见财务指标模式
    indicator_patterns = [
        (r'净利润[:：]?\s*([\-]?\d+\.?\d*)\s*亿', '净利润'),
        (r'归母净利润[:：]?\s*([\-]?\d+\.?\d*)\s*亿', '归母净利润'),
        (r'营业收入[:：]?\s*([\-]?\d+\.?\d*)\s*亿', '营业收入'),
        (r'总营收[:：]?\s*([\-]?\d+\.?\d*)\s*亿', '营业收入'),
        (r'总资产[:：]?\s*([\-]?\d+\.?\d*)\s*亿', '总资产'),
        (r'净资产[:：]?\s*([\-]?\d+\.?\d*)\s*亿', '净资产'),
        (r'BPS[:：]?\s*([\-]?\d+\.?\d*)', 'BPS'),
        (r'每股净资产[:：]?\s*([\-]?\d+\.?\d*)', 'BPS'),
        (r'EPS[:：]?\s*([\-]?\d+\.?\d*)', 'EPS'),
        (r'每股收益[:：]?\s*([\-]?\d+\.?\d*)', 'EPS'),
        (r'PE[:：]?\s*([\-]?\d+\.?\d*)', 'PE'),
        (r'PB[:：]?\s*([\-]?\d+\.?\d*)', 'PB'),
        (r'ROE[:：]?\s*([\-]?\d+\.?\d*)', 'ROE'),
        (r'毛利率[:：]?\s*([\-]?\d+\.?\d*)', '毛利率'),
        (r'净利率[:：]?\s*([\-]?\d+\.?\d*)', '净利率'),
        (r'经营现金流[:：]?\s*([\-]?\d+\.?\d*)\s*亿', '经营现金流'),
        (r'EBITDA[:：]?\s*([\-]?\d+\.?\d*)\s*亿', 'EBITDA'),
    ]
    
    for pattern, indicator_name in indicator_patterns:
        matches = re.findall(pattern, content)
        if matches:
            # 取第一个匹配值
            value = parse_value(matches[0])
            if indicator_name not in indicators:
                indicators[indicator_name] = []
            indicators[indicator_name].append(SourceValue(
                source_name="报告内数据",
                value=value,
                confidence="medium"
            ))
    
    return indicators


def create_report(results: List[ValidationResult], title: str = "多源交叉验证报告") -> str:
    """创建完整验证报告"""
    lines = []
    lines.append(f"# {title}")
    lines.append(f"\n验证时间: {datetime.now().isoformat()}")
    lines.append(f"验证指标数: {len(results)}")
    lines.append("")
    
    # 总体状态
    total_errors = sum(len(r.errors) for r in results)
    total_warnings = sum(len(r.warnings) for r in results)
    avg_score = sum(r.consistency_score for r in results) / len(results) if results else 0
    
    if total_errors > 0:
        overall_status = "❌ 未通过：存在致命数据不一致"
    elif total_warnings > 0:
        overall_status = "⚠️ 警告：存在数据差异，需要核实"
    else:
        overall_status = "✅ 通过：多源数据一致性良好"
    
    lines.append(f"## 总体状态: {overall_status}")
    lines.append(f"\n- 平均一致性评分: {avg_score:.1f}/100")
    lines.append(f"- 错误数: {total_errors}")
    lines.append(f"- 警告数: {total_warnings}")
    lines.append("")
    
    # 汇总表
    lines.append("## 验证汇总表")
    lines.append("")
    lines.append("| 指标 | 来源数 | 中位数 | 最大差异率 | 评分 | 状态 |")
    lines.append("|:---|:---:|:---:|:---:|:---:|:---:|")
    
    for r in results:
        status = "✅" if not r.errors else "❌"
        if r.warnings and not r.errors:
            status = "⚠️"
        lines.append(f"| {r.indicator} | {len(r.sources)} | {r.median_value} | {r.max_diff_pct}% | {r.consistency_score} | {status} |")
    
    lines.append("")
    
    # 详细结果
    lines.append("## 详细验证结果")
    for r in results:
        lines.append(format_validation_result(r))
    
    lines.append("")
    lines.append("---")
    lines.append("\n*报告由 Multi-Source Validator v1.0 自动生成*")
    
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='多源交叉验证脚本')
    parser.add_argument('--indicator', help='指标名称')
    parser.add_argument('--source', nargs=2, action='append', metavar=('NAME', 'VALUE'),
                        help='数据源名称和数值，可多次使用')
    parser.add_argument('--json', help='JSON文件路径（批量输入）')
    parser.add_argument('--extract', help='从报告文件中自动提取指标')
    parser.add_argument('--output', '-o', help='输出文件路径')
    parser.add_argument('--title', default='多源交叉验证报告', help='报告标题')
    
    args = parser.parse_args()
    
    results = []
    
    # 方式1：命令行输入
    if args.indicator and args.source:
        sources = []
        for name, value in args.source:
            try:
                sources.append(SourceValue(
                    source_name=name,
                    value=parse_value(value)
                ))
            except ValueError as e:
                print(f"警告: 无法解析来源'{name}'的值'{value}': {e}")
        
        if sources:
            result = validate_indicator(args.indicator, sources)
            results.append(result)
            print(format_validation_result(result))
    
    # 方式2：JSON文件输入
    elif args.json:
        with open(args.json, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        for item in data:
            indicator = item.get('indicator', '未知指标')
            sources = []
            for src in item.get('sources', []):
                sources.append(SourceValue(
                    source_name=src.get('name', '未知'),
                    value=parse_value(str(src.get('value', 0))),
                    confidence=src.get('confidence', 'medium')
                ))
            
            result = validate_indicator(indicator, sources)
            results.append(result)
    
    # 方式3：从报告提取
    elif args.extract:
        if not os.path.exists(args.extract):
            print(f"文件不存在: {args.extract}")
            return
        
        indicators = extract_indicators_from_report(args.extract)
        print(f"从报告中提取到 {len(indicators)} 个指标")
        
        for indicator_name, sources in indicators.items():
            result = validate_indicator(indicator_name, sources)
            results.append(result)
    
    else:
        parser.print_help()
        # 演示模式
        print("\n" + "="*60)
        print("演示模式：验证盐湖股份净利润")
        print("="*60)
        demo_result = validate_indicator("净利润(亿元)", [
            SourceValue("年报原始", 84.76, confidence="high"),
            SourceValue("正常化后", 65.0, confidence="high"),
            SourceValue("券商预期", 106.0, confidence="medium"),
        ])
        print(format_validation_result(demo_result))
        return
    
    # 生成报告
    if results:
        report = create_report(results, args.title)
        
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(report)
            print(f"\n验证报告已保存: {args.output}")
        else:
            print(report)
        
        # 记录日志
        log_event("multi_source_validation", {
            "indicators": [r.indicator for r in results],
            "overall_status": "pass" if not any(r.errors for r in results) else "fail",
            "avg_score": sum(r.consistency_score for r in results) / len(results)
        })


if __name__ == "__main__":
    main()
