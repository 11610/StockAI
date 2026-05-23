#!/usr/bin/env python3
"""
ralph_orchestrator.py
RALPH.md状态管理器。负责初始化、更新、读取RALPH.md任务状态文件。

用法:
    python ralph_orchestrator.py init --config my.yaml --output RALPH.md
    python ralph_orchestrator.py status --ralph RALPH.md
    python ralph_orchestrator.py update --ralph RALPH.md --field current_round --value 2
"""

import argparse
import yaml
import re
from pathlib import Path
from datetime import datetime


def parse_ralph(ralph_path: str) -> dict:
    """解析RALPH.md文件"""
    with open(ralph_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    # 提取YAML frontmatter
    frontmatter = {}
    if text.startswith('---'):
        end = text.find('---', 3)
        if end != -1:
            try:
                frontmatter = yaml.safe_load(text[3:end])
            except:
                pass
    
    return {
        'frontmatter': frontmatter,
        'text': text
    }


def save_ralph(ralph_path: str, content: dict):
    """保存RALPH.md文件"""
    # 重新构建文件
    frontmatter = content.get('frontmatter', {})
    text = content.get('text', '')
    
    # 更新frontmatter中的时间戳
    frontmatter['last_updated'] = datetime.now().isoformat()
    
    # 构建新的frontmatter
    yaml_text = yaml.dump(frontmatter, allow_unicode=True, sort_keys=False)
    
    # 替换旧的frontmatter
    if text.startswith('---'):
        end = text.find('---', 3)
        if end != -1:
            new_text = f"---\n{yaml_text}---\n{text[end+3:]}"
        else:
            new_text = f"---\n{yaml_text}---\n{text}"
    else:
        new_text = f"---\n{yaml_text}---\n{text}"
    
    with open(ralph_path, 'w', encoding='utf-8') as f:
        f.write(new_text)


def init_ralph(config_path: str, output_path: str):
    """初始化RALPH.md"""
    # 加载配置
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    # 加载模板
    template_path = Path(__file__).parent.parent / 'RALPH.md_TEMPLATE.md'
    with open(template_path, 'r', encoding='utf-8') as f:
        template = f.read()
    
    # 填充模板
    ralph_text = template.replace('[公司A]', config['targets'][0]['name'] if config['targets'] else '[公司A]')
    ralph_text = ralph_text.replace('[公司B]', config['targets'][1]['name'] if len(config['targets']) > 1 else '[公司B]')
    ralph_text = ralph_text.replace('[公司C]', config['targets'][2]['name'] if len(config['targets']) > 2 else '[公司C]')
    
    # 更新frontmatter
    content = parse_ralph_from_text(ralph_text)
    content['frontmatter']['task'] = config['workflow']['name']
    content['frontmatter']['target_version'] = config['workflow']['target_version']
    content['frontmatter']['current_round'] = 0
    content['frontmatter']['current_iteration'] = 0
    content['frontmatter']['overall_status'] = 'not_started'
    content['frontmatter']['created_at'] = datetime.now().isoformat()
    
    # 填充Targets表格
    targets_table = "| # | 公司 | 代码 | 状态 | 关注重点 |\n|---|------|------|------|----------|\n"
    for i, t in enumerate(config['targets'], 1):
        focus = ', '.join(t.get('audit_focus', [])[:2])
        targets_table += f"| {i} | {t['name']} | {t.get('code', '')} | pending | {focus} |\n"
    
    # 替换模板中的Targets部分
    ralph_text = content['text']
    # 简单替换：找到Targets部分并替换
    # 实际实现可以更精细
    
    save_ralph(output_path, content)
    print(f"RALPH.md已初始化: {output_path}")


def parse_ralph_from_text(text: str) -> dict:
    """从文本解析RALPH内容"""
    frontmatter = {}
    if text.startswith('---'):
        end = text.find('---', 3)
        if end != -1:
            try:
                frontmatter = yaml.safe_load(text[3:end])
            except:
                pass
    return {'frontmatter': frontmatter, 'text': text}


def get_status(ralph_path: str):
    """获取RALPH.md状态"""
    content = parse_ralph(ralph_path)
    fm = content['frontmatter']
    
    print(f"任务: {fm.get('task', 'N/A')}")
    print(f"目标版本: {fm.get('target_version', 'N/A')}")
    print(f"当前轮次: {fm.get('current_round', 'N/A')}")
    print(f"当前迭代: {fm.get('current_iteration', 'N/A')}")
    print(f"整体状态: {fm.get('overall_status', 'N/A')}")
    print(f"最后更新: {fm.get('last_updated', 'N/A')}")


def update_field(ralph_path: str, field: str, value: str):
    """更新RALPH.md字段"""
    content = parse_ralph(ralph_path)
    
    # 尝试解析值为正确的类型
    try:
        value = int(value)
    except ValueError:
        try:
            value = float(value)
        except ValueError:
            if value.lower() in ('true', 'false'):
                value = value.lower() == 'true'
    
    content['frontmatter'][field] = value
    save_ralph(ralph_path, content)
    print(f"已更新 {field} = {value}")


def add_evidence(ralph_path: str, round_num: int, agent_id: str, output_file: str, findings: str, search_count: int):
    """添加证据到RALPH.md"""
    content = parse_ralph(ralph_path)
    text = content['text']
    
    # 在Evidence部分添加记录
    # 这是一个简化实现，实际可以更精细地操作Markdown
    evidence_line = f"| {agent_id} | `{output_file}` | {findings[:50]}... | {search_count} | ✅ |\n"
    
    # 找到对应的Round表格并添加行
    round_header = f"### Round {round_num}"
    if round_header in text:
        # 在表格末尾添加行
        lines = text.split('\n')
        for i, line in enumerate(lines):
            if round_header in line:
                # 找到该round的表格区域
                for j in range(i+1, min(i+20, len(lines))):
                    if '| --- |' in lines[j] or '|---|' in lines[j]:
                        # 在表格最后一行后插入
                        for k in range(j+1, min(j+10, len(lines))):
                            if lines[k].strip() == '' or not lines[k].startswith('|'):
                                lines.insert(k, evidence_line.rstrip())
                                break
                        break
                break
        
        content['text'] = '\n'.join(lines)
        save_ralph(ralph_path, content)
        print(f"已添加证据: Round {round_num}, Agent {agent_id}")


def main():
    parser = argparse.ArgumentParser(description='RALPH.md状态管理器')
    subparsers = parser.add_subparsers(dest='command', help='命令')
    
    # init
    init_parser = subparsers.add_parser('init', help='初始化RALPH.md')
    init_parser.add_argument('--config', required=True, help='配置文件路径')
    init_parser.add_argument('--output', required=True, help='输出RALPH.md路径')
    
    # status
    status_parser = subparsers.add_parser('status', help='查看状态')
    status_parser.add_argument('--ralph', required=True, help='RALPH.md路径')
    
    # update
    update_parser = subparsers.add_parser('update', help='更新字段')
    update_parser.add_argument('--ralph', required=True, help='RALPH.md路径')
    update_parser.add_argument('--field', required=True, help='字段名')
    update_parser.add_argument('--value', required=True, help='字段值')
    
    # evidence
    evidence_parser = subparsers.add_parser('evidence', help='添加证据')
    evidence_parser.add_argument('--ralph', required=True, help='RALPH.md路径')
    evidence_parser.add_argument('--round', type=int, required=True, help='轮次')
    evidence_parser.add_argument('--agent', required=True, help='Agent ID')
    evidence_parser.add_argument('--file', required=True, help='输出文件')
    evidence_parser.add_argument('--findings', required=True, help='关键发现')
    evidence_parser.add_argument('--searches', type=int, required=True, help='搜索次数')
    
    args = parser.parse_args()
    
    if args.command == 'init':
        init_ralph(args.config, args.output)
    elif args.command == 'status':
        get_status(args.ralph)
    elif args.command == 'update':
        update_field(args.ralph, args.field, args.value)
    elif args.command == 'evidence':
        add_evidence(args.ralph, args.round, args.agent, args.file, args.findings, args.searches)
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
