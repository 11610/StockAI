#!/usr/bin/env python3
"""
Q3/Q4多轮报告整合工具 v1.0
整合多轮报告，生成最终产物，执行回退决策

用法:
    python tools/q3q4_merge_reports.py --stock 京东方A --code 000725 --date 2026-05-21
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from datetime import datetime


REPORTS_BASE = Path('D:/StockAI/多轮复核工作流/rounds_q3q4')
OUTPUT_BASE = Path('D:/StockAI/报告')


def find_round_reports(stock_name: str, stock_code: str, date: str) -> dict:
    """查找所有轮次的报告文件"""
    base = REPORTS_BASE / date
    reports = {
        'q3_r0': None,
        'q3_r1': None,
        'q3_r2_a': None,
        'q3_r2_b': None,
        'q3_r2_c': None,
        'q3_r2_d': None,
        'q3_r3': None,
        'q3_r4': None,
        'q4_r1': None,
        'q4_r2': None,
        'q4_r2b': None,
        'q4_r3': None,
    }
    
    if not base.exists():
        return reports
    
    patterns = {
        'q3_r0': f'*{stock_name}*R0*',
        'q3_r1': f'*{stock_name}*R1*',
        'q3_r2_a': f'*AgentA*{stock_name}*',
        'q3_r2_b': f'*AgentB*{stock_name}*',
        'q3_r2_c': f'*AgentC*{stock_name}*',
        'q3_r2_d': f'*AgentD*{stock_name}*',
        'q3_r3': f'*{stock_name}*R3*',
        'q3_r4': f'*{stock_name}*R4*',
        'q4_r1': f'*{stock_name}*R1*风险审核*',
        'q4_r2': f'*{stock_name}*R2*估值复核*',
        'q4_r2b': f'*{stock_name}*模型审核*',
        'q4_r3': f'*{stock_name}*R3*终审*',
    }
    
    for key, pattern in patterns.items():
        matches = list(base.glob(pattern))
        if matches:
            reports[key] = str(sorted(matches)[-1])
    
    return reports


def determine_audit_tier(q4_r1_text: str, q4_r3_text: str) -> str:
    """确定审计层级"""
    # 从Q4 R1和R3文本中提取审计层级
    if 'D级' in q4_r3_text or '不通过' in q4_r3_text:
        return 'D'
    if 'C级' in q4_r3_text:
        return 'C'
    if 'B级' in q4_r3_text or '有条件通过' in q4_r3_text:
        return 'B'
    if 'A级' in q4_r3_text or '全部通过' in q4_r3_text:
        return 'A'
    return 'B'  # 默认


def determine_publication_action(tier: str, fatal_issues: int) -> str:
    """确定发布行动"""
    actions = {
        'A': '正常发布',
        'B': '发布+风险提示',
        'C': '降级发布（仅通过标的）',
        'D': '不发布',
    }
    if fatal_issues > 0:
        return '不发布'
    return actions.get(tier, '不发布')


def generate_merged_report(stock_name: str, stock_code: str, date: str) -> dict:
    """生成整合报告"""
    reports = find_round_reports(stock_name, stock_code, date)
    
    # 读取Q4终审报告
    q4_r3_path = reports.get('q4_r3')
    q4_r3_text = ''
    if q4_r3_path:
        with open(q4_r3_path, 'r', encoding='utf-8') as f:
            q4_r3_text = f.read()
    
    # 读取Q4风险审核报告
    q4_r1_path = reports.get('q4_r1')
    q4_r1_text = ''
    if q4_r1_path:
        with open(q4_r1_path, 'r', encoding='utf-8') as f:
            q4_r1_text = f.read()
    
    # 确定审计层级
    tier = determine_audit_tier(q4_r1_text, q4_r3_text)
    
    # 统计致命问题
    fatal_count = q4_r3_text.count('致命') + q4_r1_text.count('致命')
    
    # 确定发布行动
    action = determine_publication_action(tier, fatal_count)
    
    merged = {
        'date': date,
        'stock_name': stock_name,
        'stock_code': stock_code,
        'audit_tier': tier,
        'publication_action': action,
        'fatal_issues': fatal_count,
        'reports': reports,
        'generated_at': datetime.now().isoformat(),
    }
    
    return merged


def main():
    parser = argparse.ArgumentParser(description='Q3/Q4多轮报告整合工具')
    parser.add_argument('--stock', required=True, help='标的名称')
    parser.add_argument('--code', required=True, help='标的代码')
    parser.add_argument('--date', default=datetime.now().strftime('%Y-%m-%d'), help='日期')
    parser.add_argument('--output', type=Path, help='输出JSON路径')
    
    args = parser.parse_args()
    
    result = generate_merged_report(args.stock, args.code, args.date)
    
    # 输出
    output_path = args.output or REPORTS_BASE / args.date / f'merged_{args.stock}_{args.code}.json'
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    print(f'整合报告已生成: {output_path}')
    print(f'审计层级: {result["audit_tier"]}')
    print(f'发布行动: {result["publication_action"]}')
    print(f'致命问题: {result["fatal_issues"]}个')


if __name__ == '__main__':
    main()
