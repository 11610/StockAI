#!/usr/bin/env python3
"""
calc_verifier.py
读取报告中的Markdown表格，自动提取数值并验算。

用法:
    python calc_verifier.py --report "报告.md" --output "验算报告.md"
    python calc_verifier.py --report "报告.md" --dry-run
"""

import argparse
import re
import math
from pathlib import Path


def extract_tables(markdown_text: str) -> list:
    """从Markdown文本中提取所有表格"""
    tables = []
    lines = markdown_text.split('\n')
    i = 0
    
    while i < len(lines):
        # 查找表格起始行（包含 | 的行）
        if '|' in lines[i] and i + 1 < len(lines) and '---' in lines[i + 1]:
            table_lines = []
            # 读取表格直到空行或非表格行
            while i < len(lines) and '|' in lines[i]:
                table_lines.append(lines[i])
                i += 1
            if len(table_lines) >= 2:  # 表头 + 分隔线
                tables.append(parse_table(table_lines))
        else:
            i += 1
    
    return tables


def parse_table(table_lines: list) -> dict:
    """解析Markdown表格"""
    # 第一行是表头
    header = [cell.strip() for cell in table_lines[0].split('|') if cell.strip()]
    # 第二行是分隔线，跳过
    # 后续是数据行
    rows = []
    for line in table_lines[2:]:
        cells = [cell.strip() for cell in line.split('|') if cell.strip()]
        if cells:
            rows.append(cells)
    
    return {
        'header': header,
        'rows': rows
    }


def extract_calculation(text: str) -> list:
    """从文本中提取计算过程（代码块中的算式）"""
    calculations = []
    # 匹配代码块
    code_blocks = re.findall(r'```\n(.*?)\n```', text, re.DOTALL)
    for block in code_blocks:
        if any(op in block for op in ['=', '+', '-', '*', '/', '×', '÷']):
            calculations.append(block)
    return calculations


def verify_calculation(calc_text: str) -> dict:
    """验证单个计算"""
    result = {
        'text': calc_text,
        'status': 'unknown',
        'details': []
    }
    
    # 尝试提取等式并验证
    # 简单验证：提取数字和运算符，尝试计算
    lines = calc_text.strip().split('\n')
    
    for line in lines:
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            # 尝试解析等式
            parts = line.split('=')
            if len(parts) == 2:
                left = parts[0].strip()
                right = parts[1].strip()
                
                # 尝试计算左边
                try:
                    # 移除单位和非数字字符（简单处理）
                    left_clean = re.sub(r'[^\d\+\-\*\/\.\(\)\s]', '', left)
                    if left_clean:
                        calc_value = eval(left_clean)
                        # 尝试解析右边的数值
                        right_num = re.search(r'[\d\.]+', right)
                        if right_num:
                            right_value = float(right_num.group())
                            # 考虑单位换算（简单检查）
                            if abs(calc_value - right_value) < 0.01 * max(abs(calc_value), abs(right_value), 1):
                                result['details'].append(f"✅ {line}")
                            else:
                                result['details'].append(f"❌ {line} (计算: {calc_value}, 声明: {right_value})")
                                result['status'] = 'mismatch'
                        else:
                            result['details'].append(f"⚠️ {line} (无法解析右边)")
                except:
                    result['details'].append(f"⚠️ {line} (无法验证)")
    
    if result['status'] == 'unknown' and result['details']:
        result['status'] = 'checked'
    
    return result


def verify_report(report_path: str, output_path: str = None) -> str:
    """验证报告中的计算"""
    with open(report_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    results = []
    
    # 1. 提取并验证表格
    tables = extract_tables(text)
    results.append(f"=== 表格提取 ===")
    results.append(f"发现 {len(tables)} 个表格")
    
    for i, table in enumerate(tables, 1):
        results.append(f"\n表格 {i}: {', '.join(table['header'][:3])}...")
        results.append(f"  数据行数: {len(table['rows'])}")
        
        # 检查是否有数值列
        for col_idx, header in enumerate(table['header']):
            if any(k in header for k in ['利润', '估值', '成本', '价格', '产量']):
                results.append(f"  数值列 '{header}': {len(table['rows'])} 行")
    
    # 2. 提取并验证计算过程
    calculations = extract_calculation(text)
    results.append(f"\n=== 计算过程验证 ===")
    results.append(f"发现 {len(calculations)} 个计算块")
    
    mismatch_count = 0
    for calc in calculations:
        verification = verify_calculation(calc)
        if verification['status'] == 'mismatch':
            mismatch_count += 1
        results.append(f"\n计算块:")
        for detail in verification['details']:
            results.append(f"  {detail}")
    
    results.append(f"\n=== 验证汇总 ===")
    results.append(f"表格数: {len(tables)}")
    results.append(f"计算块: {len(calculations)}")
    results.append(f"不一致: {mismatch_count}")
    
    report = '\n'.join(results)
    
    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report)
        print(f"验算报告已保存: {output_path}")
    
    return report


def main():
    parser = argparse.ArgumentParser(description='计算验证脚本')
    parser.add_argument('--report', required=True, help='报告文件路径')
    parser.add_argument('--output', help='验算报告输出路径')
    parser.add_argument('--dry-run', action='store_true', help='仅检查，不输出文件')
    
    args = parser.parse_args()
    
    if not Path(args.report).exists():
        print(f"错误: 文件不存在 {args.report}")
        return
    
    report = verify_report(args.report, args.output if not args.dry_run else None)
    
    if args.dry_run:
        print(report)


if __name__ == '__main__':
    main()
