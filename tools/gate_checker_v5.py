#!/usr/bin/env python3
"""
质量门控检查器 v1.0 (适配五维框架)
自动检查Q3/Q4报告是否符合质量门控标准

用法:
    python tools/gate_checker_v5.py --stage Q3 --report Q3_xxx_R3.md
    python tools/gate_checker_v5.py --stage Q4 --report Q4_xxx_R3.md
"""
from __future__ import annotations
import argparse
import re
import json
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class GateCheck:
    gate_name: str
    required: str
    found: str
    passed: bool
    notes: str = ""


# Q3 质量门控定义
Q3_GATES = {
    'mandatory_sections': {
        'name': '9个强制章节完整',
        'check': lambda text: all(s in text for s in [
            '估值方法论', '参数分类', '估值计算', '利润预测',
            '交易价格', '假设清单', '审核历史', '执行证据'
        ]),
        'required': '8+个强制章节',
    },
    'trading_elements': {
        'name': 'Step 5.1量化交易价格体系',
        'check': lambda text: all(s in text for s in [
            '买入价', '止损价', '目标价', '赔率'
        ]),
        'required': '买入价+止损价+目标价+赔率',
    },
    'formula_completeness': {
        'name': '利润预测算式完整(v5.2 C.1)',
        'check': lambda text: all(s in text for s in [
            '驱动1', '驱动2', '总营收', '净利润', '归母净利润'
        ]),
        'required': '驱动1+驱动2+总营收+净利润+归母净利',
    },
    'self_check': {
        'name': '会话启动自检清单',
        'check': lambda text: '时间确认' in text and '数据新鲜度' in text,
        'required': '自检清单已执行',
    },
    'l3_checks': {
        'name': 'L3终审事项核查',
        'check': lambda text: 'L3终审' in text or 'L3核查' in text,
        'required': 'L3核查已执行',
    },
}

# Q4 质量门控定义
Q4_GATES = {
    'stage1': {
        'name': 'Stage1硬性淘汰检查',
        'check': lambda text: all(s in text for s in ['H1', 'H2', 'H3', 'H4', 'H5']),
        'required': 'H1~H5全部检查',
    },
    'stage2_modules': {
        'name': 'Stage2 8个模块完整',
        'check': lambda text: all(s in text for s in [
            '模块一', '模块二', '模块三', '模块四',
            '模块五', '模块六', '模块七', '模块八'
        ]),
        'required': '8个模块',
    },
    'stage3_gates': {
        'name': 'Stage3五道门控',
        'check': lambda text: all(s in text for s in ['G1', 'G2', 'G3', 'G4', 'G5']),
        'required': '5/5门控',
    },
    'fresh_context': {
        'name': 'Fresh Context独立审查',
        'check': lambda text: 'Fresh Context' in text or '独立审查' in text,
        'required': 'Fresh Context已完成',
    },
    'model_audit': {
        'name': '估值模型审核',
        'check': lambda text: '模型审核' in text or '14项' in text,
        'required': '模型审核已完成',
    },
}


def check_report(text: str, stage: str) -> list[GateCheck]:
    """检查报告是否符合门控标准"""
    gates = Q3_GATES if stage == 'Q3' else Q4_GATES
    results = []
    
    for gate_id, gate_def in gates.items():
        passed = gate_def['check'](text)
        results.append(GateCheck(
            gate_name=gate_def['name'],
            required=gate_def['required'],
            found='已找到' if passed else '未找到',
            passed=passed,
        ))
    
    return results


def main():
    parser = argparse.ArgumentParser(description='质量门控检查器')
    parser.add_argument('--stage', choices=['Q3', 'Q4'], required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--output', type=Path, help='输出JSON路径')
    
    args = parser.parse_args()
    
    with open(args.report, 'r', encoding='utf-8') as f:
        text = f.read()
    
    results = check_report(text, args.stage)
    passed = sum(1 for r in results if r.passed)
    total = len(results)
    
    output = {
        'stage': args.stage,
        'report': str(args.report),
        'total_gates': total,
        'passed': passed,
        'failed': total - passed,
        'pass_rate': passed / total * 100,
        'overall_passed': passed == total,
        'results': [asdict(r) for r in results],
    }
    
    # 打印结果
    print(f'\n{"="*60}')
    print(f'{args.stage} 质量门控检查结果')
    print(f'{"="*60}')
    for r in results:
        status = '[PASS] PASS' if r.passed else '[FAIL] FAIL'
        print(f'{status} | {r.gate_name}')
        if not r.passed:
            print(f'       要求: {r.required}')
    print(f'{"="*60}')
    print(f'总计: {passed}/{total} 通过 ({output["pass_rate"]:.0f}%)')
    print(f'总体: {"[PASS] 通过" if output["overall_passed"] else "[FAIL] 未通过"}')
    
    # 保存结果
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(output, f, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
