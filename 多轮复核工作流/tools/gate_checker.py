#!/usr/bin/env python3
"""
gate_checker.py
五道强制门控检查。每轮完成后运行，检查是否全部通过。

用法:
    python gate_checker.py --round 1 --ralph RALPH.md --outputs round1/
    python gate_checker.py --final --ralph RALPH.md
"""

import argparse
import re
from pathlib import Path


def check_gate_1_search(outputs_dir: str) -> dict:
    """Gate 1: 搜索门控 - 每个Agent搜索≥8次"""
    results = {'status': 'pass', 'details': [], 'failures': []}
    
    output_path = Path(outputs_dir)
    if not output_path.exists():
        results['status'] = 'fail'
        results['details'].append(f"输出目录不存在: {outputs_dir}")
        return results
    
    for agent_file in output_path.glob('*.md'):
        text = agent_file.read_text(encoding='utf-8')
        
        # 统计搜索日志中的行数
        search_count = 0
        if '## 搜索日志' in text or '## 搜索' in text:
            # 简单统计表格行数
            lines = text.split('\n')
            in_search_table = False
            for line in lines:
                if '## 搜索' in line:
                    in_search_table = True
                elif in_search_table and line.startswith('##'):
                    in_search_table = False
                elif in_search_table and '|' in line and not '---' in line:
                    search_count += 1
        
        # 也尝试从完成承诺中读取
        promise_match = re.search(r'搜索次数[≥>=:]\s*(\d+)', text)
        if promise_match:
            search_count = max(search_count, int(promise_match.group(1)))
        
        if search_count < 8:
            results['status'] = 'fail'
            results['failures'].append(f"{agent_file.name}: 搜索次数 {search_count} < 8")
        else:
            results['details'].append(f"{agent_file.name}: 搜索次数 {search_count} ✅")
    
    return results


def check_gate_2_calc(outputs_dir: str) -> dict:
    """Gate 2: 计算复现门控 - 所有数值展示完整算式"""
    results = {'status': 'pass', 'details': [], 'failures': []}
    
    output_path = Path(outputs_dir)
    if not output_path.exists():
        results['status'] = 'fail'
        results['details'].append(f"输出目录不存在: {outputs_dir}")
        return results
    
    for agent_file in output_path.glob('*.md'):
        text = agent_file.read_text(encoding='utf-8')
        
        # 检查是否有计算复现章节
        has_calc_section = '## 计算' in text or '### 计算' in text or '```' in text
        
        # 检查是否有算式（包含=的代码块）
        has_equations = bool(re.search(r'```\n.*=.*\n```', text, re.DOTALL))
        
        if not has_calc_section and not has_equations:
            results['status'] = 'fail'
            results['failures'].append(f"{agent_file.name}: 未找到计算复现")
        else:
            results['details'].append(f"{agent_file.name}: 计算复现 ✅")
    
    return results


def check_gate_3_cross_company(outputs_dir: str) -> dict:
    """Gate 3: 横向一致性门控 - 修正跨公司同步"""
    results = {'status': 'pass', 'details': [], 'failures': []}
    
    output_path = Path(outputs_dir)
    if not output_path.exists():
        results['status'] = 'fail'
        return results
    
    for agent_file in output_path.glob('*.md'):
        text = agent_file.read_text(encoding='utf-8')
        
        # 检查是否有横向一致性检查章节
        has_cross = '横向一致性' in text or '横向' in text
        
        if not has_cross:
            results['status'] = 'fail'
            results['failures'].append(f"{agent_file.name}: 未进行横向一致性检查")
        else:
            results['details'].append(f"{agent_file.name}: 横向一致性检查 ✅")
    
    return results


def check_gate_4_annual_report(outputs_dir: str) -> dict:
    """Gate 4: 年报数据源门控 - 关键假设有年报支撑"""
    results = {'status': 'pass', 'details': [], 'failures': []}
    
    output_path = Path(outputs_dir)
    if not output_path.exists():
        results['status'] = 'fail'
        return results
    
    for agent_file in output_path.glob('*.md'):
        text = agent_file.read_text(encoding='utf-8')
        
        # 检查是否引用了年报
        has_annual = '年报' in text or '年度报告' in text or '附注' in text
        
        # 从完成承诺中读取
        promise_match = re.search(r'年报引用[：:]\s*(\d+)', text)
        annual_count = int(promise_match.group(1)) if promise_match else (1 if has_annual else 0)
        
        if annual_count < 1:
            results['status'] = 'fail'
            results['failures'].append(f"{agent_file.name}: 年报引用 {annual_count} < 1")
        else:
            results['details'].append(f"{agent_file.name}: 年报引用 {annual_count} ✅")
    
    return results


def check_gate_5_red_team(outputs_dir: str) -> dict:
    """Gate 5: 红队质疑门控 - 红队提交质疑报告"""
    results = {'status': 'pass', 'details': [], 'failures': []}
    
    output_path = Path(outputs_dir)
    if not output_path.exists():
        results['status'] = 'fail'
        return results
    
    # 查找红队Agent的输出
    red_team_files = list(output_path.glob('*R*')) + list(output_path.glob('*red*')) + list(output_path.glob('*红队*'))
    
    if not red_team_files:
        results['status'] = 'fail'
        results['failures'].append("未找到红队Agent输出")
        return results
    
    for rt_file in red_team_files:
        text = rt_file.read_text(encoding='utf-8')
        
        # 检查是否有质疑报告
        has_challenge = '质疑' in text or '最不认同' in text or '反向证据' in text
        
        if not has_challenge:
            results['status'] = 'fail'
            results['failures'].append(f"{rt_file.name}: 未提交有效质疑")
        else:
            results['details'].append(f"{rt_file.name}: 质疑报告 ✅")
    
    return results


def check_all_gates(round_num: int, outputs_dir: str) -> dict:
    """检查所有五道门控"""
    gates = {
        'Gate 1 (搜索)': check_gate_1_search(outputs_dir),
        'Gate 2 (计算)': check_gate_2_calc(outputs_dir),
        'Gate 3 (横向)': check_gate_3_cross_company(outputs_dir),
        'Gate 4 (年报)': check_gate_4_annual_report(outputs_dir),
        'Gate 5 (红队)': check_gate_5_red_team(outputs_dir),
    }
    
    all_pass = all(g['status'] == 'pass' for g in gates.values())
    
    return {
        'round': round_num,
        'all_pass': all_pass,
        'gates': gates
    }


def print_report(report: dict):
    """打印门控检查报告"""
    print(f"\n=== Round {report['round']} 门控检查报告 ===")
    print()
    
    for gate_name, gate_result in report['gates'].items():
        status_icon = '✅' if gate_result['status'] == 'pass' else '❌'
        print(f"{status_icon} {gate_name}: {gate_result['status'].upper()}")
        
        for detail in gate_result['details']:
            print(f"   {detail}")
        
        for failure in gate_result['failures']:
            print(f"   ⚠️  {failure}")
    
    print()
    if report['all_pass']:
        print("🎉 所有门控通过！可以进入下一轮。")
    else:
        print("⚠️ 部分门控未通过，触发Ralph自纠正循环。")
        print("请查看失败项，让相关Agent进行迭代修正。")


def main():
    parser = argparse.ArgumentParser(description='五道强制门控检查')
    parser.add_argument('--round', type=int, required=True, help='轮次编号')
    parser.add_argument('--outputs', required=True, help='Agent输出目录')
    parser.add_argument('--ralph', help='RALPH.md路径（可选，用于更新状态）')
    parser.add_argument('--final', action='store_true', help='最终检查模式')
    
    args = parser.parse_args()
    
    report = check_all_gates(args.round, args.outputs)
    print_report(report)
    
    # 更新RALPH.md状态（如果提供）
    if args.ralph and Path(args.ralph).exists():
        # 这里可以添加更新RALPH.md的逻辑
        pass


if __name__ == '__main__':
    main()
