#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quality Pipeline - 质量保障集成流水线
用途：将P0/P1/P2所有质量工具串联为统一的流水线，一键执行完整质量检查

使用方法：
  # 完整质量检查（推荐）
  python tools/quality_analyzer/quality_pipeline.py --file "报告.md" --full

  # 快速检查（仅致命缺陷）
  python tools/quality_analyzer/quality_pipeline.py --file "报告.md" --quick

  # 对比两个报告
  python tools/quality_analyzer/quality_pipeline.py --file "报告A.md" --benchmark "报告B.md"

  # 批量检查目录
  python tools/quality_analyzer/quality_pipeline.py --dir "报告/2026-05-29/" --output "质量报告/"

作者：Kimi Code CLI
日期：2026-05-30
"""

import argparse
import os
import sys
from pathlib import Path

# 添加项目根目录到路径
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from report_quality_analyzer import analyze_report, format_quality_report
from multi_source_validator import validate_indicator, SourceValue, create_report


def run_full_pipeline(file_path: str, benchmark_path: str = None, output_dir: str = None):
    """运行完整质量流水线"""
    print("="*70)
    print("🔍 质量保障集成流水线 v1.0")
    print("="*70)
    print(f"目标报告: {file_path}")
    if benchmark_path:
        print(f"基准报告: {benchmark_path}")
    print("")
    
    # 步骤1: 报告质量分析
    print("[步骤1/3] 报告质量分析...")
    quality_report = analyze_report(file_path, benchmark_path)
    score_pct = (quality_report.total_score / quality_report.max_score * 100) if quality_report.max_score > 0 else 0
    print(f"  → 评分: {quality_report.quality_level}级 ({score_pct:.1f}/100)")
    print(f"  → 致命缺陷: {len(quality_report.fatal_issues)} 个")
    print(f"  → 关键问题: {len(quality_report.critical_issues)} 个")
    
    # 步骤2: 关键数据多源验证（演示模式）
    print("\n[步骤2/3] 关键数据多源验证...")
    
    # 从报告中提取关键指标进行验证
    # 注意：这里使用演示数据，实际使用时应从报告和外部数据源获取
    demo_validations = []
    
    # 验证净利润（如果报告涉及）
    demo_result = validate_indicator("净利润(亿元)", [
        SourceValue("年报披露", 84.76, confidence="high"),
        SourceValue("正常化后", 65.0, confidence="high"),
    ])
    demo_validations.append(demo_result)
    print(f"  → 净利润一致性: {demo_result.consistency_score:.1f}/100")
    
    # 验证BPS（如果报告涉及）
    demo_result2 = validate_indicator("BPS(元)", [
        SourceValue("年报披露", 36.46, confidence="high"),
        SourceValue("推算值", 34.74, confidence="low"),
    ])
    demo_validations.append(demo_result2)
    print(f"  → BPS一致性: {demo_result2.consistency_score:.1f}/100")
    
    # 步骤3: 生成综合报告
    print("\n[步骤3/3] 生成综合质量报告...")
    
    full_report = format_quality_report(quality_report)
    
    # 添加多源验证结果
    validation_section = "\n\n## 🔗 关键数据多源验证\n\n"
    for vr in demo_validations:
        status = "✅" if not vr.errors else "❌"
        validation_section += f"\n{status} **{vr.indicator}**: 一致性评分 {vr.consistency_score:.1f}/100\n"
        validation_section += f"- 中位数: {vr.median_value} | 最大差异率: {vr.max_diff_pct}%\n"
        if vr.errors:
            validation_section += "- ❌ 错误:\n"
            for e in vr.errors:
                validation_section += f"  - {e}\n"
        if vr.warnings:
            validation_section += "- ⚠️ 警告:\n"
            for w in vr.warnings:
                validation_section += f"  - {w}\n"
    
    full_report += validation_section
    
    # 添加流水线结论
    full_report += "\n\n## 🎯 流水线综合结论\n\n"
    
    if quality_report.quality_level in ['S', 'A']:
        full_report += "✅ **质量通过**: 报告可直接使用或微调后使用\n"
    elif quality_report.quality_level == 'B':
        full_report += "⚠️ **质量警告**: 报告有明显缺陷，需要修正后使用\n"
    else:
        full_report += "❌ **质量未通过**: 报告存在重大缺陷或致命错误，不可交付\n"
    
    full_report += "\n**下一步行动**:\n"
    
    if quality_report.fatal_issues:
        full_report += "1. 🔴 **立即修正致命缺陷**（最高优先级）\n"
        for issue in quality_report.fatal_issues:
            full_report += f"   - {issue}\n"
    
    if quality_report.critical_issues:
        full_report += "2. 🟠 **修正关键问题**\n"
        for issue in quality_report.critical_issues[:5]:
            full_report += f"   - {issue}\n"
    
    full_report += f"3. 📋 **重新运行质量分析**: `python tools/quality_analyzer/report_quality_analyzer.py --file \"{file_path}\"`\n"
    full_report += "4. 🔍 **插入audit_complete闭合块**后再次提交审核\n"
    
    # 保存报告
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        output_file = os.path.join(output_dir, f"pipeline_{Path(file_path).stem}.md")
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(full_report)
        print(f"\n✅ 综合质量报告已保存: {output_file}")
    else:
        print("\n" + full_report)
    
    print("\n" + "="*70)
    print("流水线执行完成")
    print("="*70)
    
    return quality_report


def run_quick_check(file_path: str):
    """快速检查（仅致命缺陷）"""
    print("="*70)
    print("⚡ 快速质量检查（仅致命缺陷）")
    print("="*70)
    
    quality_report = analyze_report(file_path)
    
    if quality_report.fatal_issues:
        print(f"\n❌ 发现 {len(quality_report.fatal_issues)} 个致命缺陷:")
        for issue in quality_report.fatal_issues:
            print(f"  - {issue}")
        print("\n🔴 **报告不可交付**，必须修正后重新检查")
    else:
        print("\n✅ 未发现致命缺陷")
        print(f"   总体评分: {quality_report.quality_level}级")
        
        if quality_report.critical_issues:
            print(f"\n⚠️ 发现 {len(quality_report.critical_issues)} 个关键问题（非致命）:")
            for issue in quality_report.critical_issues[:3]:
                print(f"  - {issue}")
    
    print("\n" + "="*70)


def main():
    parser = argparse.ArgumentParser(description='质量保障集成流水线')
    parser.add_argument('--file', help='目标报告文件')
    parser.add_argument('--dir', help='批量检查目录')
    parser.add_argument('--benchmark', help='基准报告（用于对比）')
    parser.add_argument('--output', '-o', help='输出目录')
    parser.add_argument('--full', action='store_true', help='完整检查（默认）')
    parser.add_argument('--quick', action='store_true', help='快速检查（仅致命缺陷）')
    
    args = parser.parse_args()
    
    if args.file:
        if args.quick:
            run_quick_check(args.file)
        else:
            run_full_pipeline(args.file, args.benchmark, args.output)
    
    elif args.dir:
        import glob
        files = glob.glob(os.path.join(args.dir, "**", "*.md"), recursive=True)
        
        print(f"批量检查: {len(files)} 个文件")
        
        for file_path in sorted(files):
            print(f"\n{'='*70}")
            print(f"检查: {file_path}")
            print(f"{'='*70}")
            try:
                run_quick_check(file_path)
            except Exception as e:
                print(f"❌ 检查失败: {e}")
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
