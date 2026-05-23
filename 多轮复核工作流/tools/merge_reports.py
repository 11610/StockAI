#!/usr/bin/env python3
"""
merge_reports.py
整合四轮Agent的输出，生成统一的复核报告。

用法:
    python merge_reports.py --config my.yaml --ralph RALPH.md --rounds round1/ round2/ round3/ round4/ --output final_report.md
"""

import argparse
import yaml
from pathlib import Path
from datetime import datetime


def load_config(config_path: str) -> dict:
    """加载配置文件"""
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def load_agent_outputs(round_dir: str) -> list:
    """加载某轮所有Agent的输出"""
    outputs = []
    round_path = Path(round_dir)
    if not round_path.exists():
        return outputs
    
    for agent_file in sorted(round_path.glob('*.md')):
        with open(agent_file, 'r', encoding='utf-8') as f:
            outputs.append({
                'agent': agent_file.stem,
                'content': f.read()
            })
    
    return outputs


def extract_findings(content: str) -> list:
    """从Agent输出中提取关键发现"""
    findings = []
    
    # 查找关键发现表格
    lines = content.split('\n')
    in_findings = False
    
    for line in lines:
        if '关键发现' in line or '发现' in line:
            in_findings = True
        if in_findings and '|' in line and '致命' in line:
            cells = [c.strip() for c in line.split('|') if c.strip()]
            if len(cells) >= 3:
                findings.append({
                    'level': cells[0],
                    'issue': cells[1] if len(cells) > 1 else '',
                    'impact': cells[2] if len(cells) > 2 else ''
                })
    
    return findings


def extract_valuations(content: str) -> dict:
    """从内容中提取估值数据"""
    valuations = {}
    
    # 查找估值相关数字
    import re
    
    # 匹配 "估值 = XX亿" 或 "每股估值 = XX元"
    valuation_matches = re.findall(r'估值[:=]\s*([\d\.]+)\s*亿', content)
    if valuation_matches:
        valuations['total'] = float(valuation_matches[0])
    
    per_share_matches = re.findall(r'每股[:=]?\s*([\d\.]+)\s*元', content)
    if per_share_matches:
        valuations['per_share'] = float(per_share_matches[0])
    
    return valuations


def generate_report(config: dict, ralph_path: str, round_dirs: list, output_path: str):
    """生成最终复核报告"""
    
    # 加载各轮输出
    all_rounds = {}
    for i, rd in enumerate(round_dirs, 1):
        all_rounds[f'round{i}'] = load_agent_outputs(rd)
    
    # 提取所有关键发现
    all_findings = []
    for round_name, agents in all_rounds.items():
        for agent in agents:
            findings = extract_findings(agent['content'])
            for f in findings:
                f['round'] = round_name
                f['agent'] = agent['agent']
                all_findings.append(f)
    
    # 按等级分类
    fatal = [f for f in all_findings if '致命' in f.get('level', '')]
    major = [f for f in all_findings if '重大' in f.get('level', '')]
    minor = [f for f in all_findings if '一般' in f.get('level', '')]
    
    # 生成报告
    report_lines = []
    report_lines.append(f"# {config['workflow']['name']}（多轮复核报告）")
    report_lines.append("")
    report_lines.append(f"**分析日期**: {datetime.now().strftime('%Y-%m-%d')}")
    report_lines.append(f"**复核对象**: {config['workflow']['target_version']}")
    report_lines.append(f"**复核方法**: 多Agent并行审查 + Ralph Loop自纠正 + Python精确验算")
    report_lines.append("")
    
    # 一、复核总览
    report_lines.append("## 一、复核总览")
    report_lines.append("")
    
    total_agents = sum(len(agents) for agents in all_rounds.values())
    report_lines.append(f"- **复核轮次**: 5轮（4轮Agent + 1轮Python自动化）")
    report_lines.append(f"- **Agent总数**: {total_agents}个")
    report_lines.append(f"- **关键发现**: 致命{len(fatal)}个 / 重大{len(major)}个 / 一般{len(minor)}个")
    report_lines.append("")
    
    # 二、逐项复核结论
    report_lines.append("## 二、逐项复核结论")
    report_lines.append("")
    
    for target in config['targets']:
        report_lines.append(f"### 2.{config['targets'].index(target) + 1} {target['name']}")
        report_lines.append("")
        
        # 汇总该公司的所有发现
        company_findings = [f for f in all_findings if target['name'] in f.get('issue', '')]
        if company_findings:
            report_lines.append("| 等级 | 问题 | 涉及板块 | 估值影响 |")
            report_lines.append("|------|------|----------|----------|")
            for f in company_findings[:10]:  # 限制显示数量
                report_lines.append(f"| {f.get('level', '')} | {f.get('issue', '')[:50]} | {f.get('impact', '')[:30]} |")
            report_lines.append("")
        else:
            report_lines.append("未发现明显问题。")
            report_lines.append("")
    
    # 三、核心洞察
    report_lines.append("## 三、核心洞察")
    report_lines.append("")
    
    if fatal:
        report_lines.append(f"### 致命发现（{len(fatal)}个）")
        report_lines.append("")
        for f in fatal[:5]:
            report_lines.append(f"- **{f.get('issue', '')}**（{f['round']}/{f['agent']}）")
        report_lines.append("")
    
    if major:
        report_lines.append(f"### 重大发现（{len(major)}个）")
        report_lines.append("")
        for f in major[:5]:
            report_lines.append(f"- {f.get('issue', '')}（{f['round']}/{f['agent']}）")
        report_lines.append("")
    
    # 四、方法论反思
    report_lines.append("## 四、方法论反思")
    report_lines.append("")
    report_lines.append("1. **确认偏见**：多轮审计存在内在风险——后续Agent倾向于确认前任结论。第四轮Fresh Context是解决之道。")
    report_lines.append("2. **选择性执法**：发现的问题必须跨公司同步修正，否则横向对比失真。")
    report_lines.append("3. **计算错误**：复杂权益结构中的多层股权/分成关系，容易出现重复扣减。")
    report_lines.append("4. **数据源盲区**：年报附注中的减值测试数据常被忽略，但极其重要。")
    report_lines.append("")
    
    # 五、局限性与免责声明
    report_lines.append("## 五、局限性与免责声明")
    report_lines.append("")
    report_lines.append("1. **口径不确定性**：如果原始模型未标注含税/不含税，修正可能存在假设误差。")
    report_lines.append("2. **评估报告成本**：采矿权评估报告中的成本为理论假设，实际成本可能超支。")
    report_lines.append("3. **市值波动**：市值法受股价波动影响，反映的是当前可变现价值。")
    report_lines.append("4. **本报告仅供研究参考，不构成投资建议。**")
    report_lines.append("")
    
    report_lines.append(f"**报告生成时间**: {datetime.now().isoformat()}")
    report_lines.append("**复核Agent总数**: {}".format(total_agents))
    
    # 写入文件
    report_text = '\n'.join(report_lines)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(report_text)
    
    print(f"最终报告已生成: {output_path}")
    return report_text


def main():
    parser = argparse.ArgumentParser(description='整合多轮复核报告')
    parser.add_argument('--config', required=True, help='配置文件路径')
    parser.add_argument('--ralph', required=True, help='RALPH.md路径')
    parser.add_argument('--rounds', nargs='+', required=True, help='各轮输出目录')
    parser.add_argument('--output', required=True, help='最终报告输出路径')
    
    args = parser.parse_args()
    
    config = load_config(args.config)
    
    generate_report(config, args.ralph, args.rounds, args.output)


if __name__ == '__main__':
    main()
