#!/usr/bin/env python3
"""
generate_prompts.py
根据config.yaml生成每轮Agent的完整提示词文件。

用法:
    python generate_prompts.py --config my_analysis.yaml --output-dir prompts/generated/
"""

import argparse
import yaml
import os
from pathlib import Path


def load_config(config_path: str) -> dict:
    """加载配置文件"""
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def load_template(template_path: str) -> str:
    """加载提示词模板"""
    with open(template_path, 'r', encoding='utf-8') as f:
        return f.read()


def fill_template(template: str, config: dict, company: dict = None, round_cfg: dict = None) -> str:
    """填充模板变量"""
    result = template
    
    # 全局替换
    result = result.replace('[公司A]', config['targets'][0]['name'] if len(config['targets']) > 0 else '[公司A]')
    result = result.replace('[公司B]', config['targets'][1]['name'] if len(config['targets']) > 1 else '[公司B]')
    result = result.replace('[公司C]', config['targets'][2]['name'] if len(config['targets']) > 2 else '[公司C]')
    
    # 特定公司替换
    if company:
        result = result.replace('[公司X]', company['name'])
        result = result.replace('[股票代码]', company.get('code', ''))
        # 替换关注点
        focus = company.get('audit_focus', [])
        for i, f in enumerate(focus[:3], 1):
            result = result.replace(f'[关注点{i}]', f)
    
    return result


def generate_round_prompts(config: dict, round_name: str, output_dir: str):
    """生成某一轮的所有Agent提示词"""
    round_cfg = config['rounds'][round_name]
    targets = config['targets']
    
    round_dir = Path(output_dir) / round_name
    round_dir.mkdir(parents=True, exist_ok=True)
    
    # 加载基础模板
    base_dir = Path(__file__).parent.parent / 'prompts' / 'base'
    system_prompt = load_template(base_dir / 'system_prompt.md')
    output_format = load_template(base_dir / 'output_format.md')
    completion_promise = load_template(base_dir / 'completion_promise.md')
    anti_bias = load_template(base_dir / 'anti_bias_rules.md')
    ralph_instructions = load_template(base_dir / 'ralph_loop_instructions.md')
    
    # 基础前缀（所有Agent共享）
    base_prefix = f"""{system_prompt}

{ralph_instructions}

{anti_bias}

{output_format}

{completion_promise}

---

"""
    
    # 为每个Agent生成提示词
    round_num = round_name.replace('round', '')
    template_dir = Path(__file__).parent.parent / 'prompts' / round_name
    
    for agent in round_cfg.get('agents', []):
        agent_id = agent['id']
        template_file = template_dir / f"{agent_id.lower()}.md"
        
        if template_file.exists():
            template = load_template(template_file)
        else:
            # 尝试找通用模板
            template = f"# Round {round_num} Agent {agent_id}: {agent['name']}\n\n{agent['task']}"
        
        # 确定对应的公司
        company = None
        if '公司A' in template or '1A' in agent_id:
            company = targets[0] if len(targets) > 0 else None
        elif '公司B' in template or '1B' in agent_id:
            company = targets[1] if len(targets) > 1 else None
        elif '公司C' in template or '1C' in agent_id:
            company = targets[2] if len(targets) > 2 else None
        
        # 填充模板
        filled = fill_template(template, config, company, round_cfg)
        
        # 添加基础前缀
        full_prompt = base_prefix + filled
        
        # 写入文件
        output_file = round_dir / f"{agent_id}_{agent['name'].replace(' ', '_').replace('/', '_')}.md"
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(full_prompt)
        
        print(f"  生成: {output_file}")


def main():
    parser = argparse.ArgumentParser(description='生成多轮复核Agent提示词')
    parser.add_argument('--config', required=True, help='配置文件路径')
    parser.add_argument('--output-dir', default='prompts/generated', help='输出目录')
    parser.add_argument('--round', help='仅生成指定轮次（如 round1）')
    
    args = parser.parse_args()
    
    # 加载配置
    config = load_config(args.config)
    
    # 创建输出目录
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"任务: {config['workflow']['name']}")
    print(f"目标: {[t['name'] for t in config['targets']]}")
    print(f"输出目录: {output_dir}")
    print()
    
    # 生成各轮提示词
    rounds = config['rounds']
    if args.round:
        if args.round in rounds:
            print(f"=== 生成 {args.round} 提示词 ===")
            generate_round_prompts(config, args.round, str(output_dir))
        else:
            print(f"错误: 轮次 {args.round} 不存在")
            return
    else:
        for round_name in rounds:
            if round_name == 'round5':  # Round 5是自动化，无Agent
                continue
            print(f"=== 生成 {round_name} 提示词 ===")
            generate_round_prompts(config, round_name, str(output_dir))
            print()
    
    print("生成完成！")
    print(f"提示词文件位于: {output_dir}")


if __name__ == '__main__':
    main()
