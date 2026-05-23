"""
Q3个股筛选质量门控 V2 Process-Quality Focused
移除计数型数据正确性检查，专注过程质量与执行纪律
支持：完整报告检查 + 分Step检查（增量生成用）
"""
import argparse
import re
import sys
from pathlib import Path
from datetime import datetime

REQUIRED_STEPS = [
    'Step 0', 'Step 1', 'Step 2', 'Step 3', 'Step 4',
    'Step 5', 'Step 5.1', 'Step 6', 'Step 7', 'Step 8', 'Step 9',
]

# === 分Step检查标准（增量生成用）===
STEP_STANDARDS = {
    'Step 0': {
        'name': 'Step 0: 供应链瓶颈猎手',
        'min_lines': 40,
        'keywords': ['BOM', '第一层', '第二层', '第三层', '瓶颈', '四要素', '项目铁律', '终端'],
    },
    'Step 1': {
        'name': 'Step 1: 技术面+宏观周期初筛',
        'min_lines': 30,
        'keywords': ['A轨', 'B轨', '候选池', '排除', '涨幅', '宏观'],
    },
    'Step 2': {
        'name': 'Step 2: 行业周期阶段判断',
        'min_lines': 20,
        'keywords': ['需求端', '供给端', '竞争格局', '政策支持', '周期', '定位'],
    },
    'Step 3': {
        'name': 'Step 3: 财报与公告深读',
        'min_lines': 50,
        'keywords': ['靠什么赚钱', '未来盈利', '公告', '财报', '商业模式', '护城河', '评级'],
    },
    'Step 4': {
        'name': 'Step 4: 故事可持续性检验',
        'min_lines': 15,
        'keywords': ['机构', '增持', '赛道', '政策', '承接者', '可持续', '故事'],
    },
    'Step 5': {
        'name': 'Step 5: 利润预测与目标市值',
        'min_lines': 40,
        'keywords': ['净利润', '2027E', '2029E', '2031E', 'DCF', '重复计算', '估值', 'PE'],
    },
    'Step 5.1': {
        'name': 'Step 5.1: 量化交易价格体系',
        'min_lines': 25,
        'keywords': ['买入价', '止损价', '目标价', '赔率', '敏感性', '止盈', '分阶段'],
    },
    'Step 6': {
        'name': 'Step 6: 基本面硬性门槛复核',
        'min_lines': 20,
        'keywords': ['PE', 'PB', '负债率', '涨幅', '累涨', '启动天数', '门槛'],
    },
    'Step 7': {
        'name': 'Step 7: 综合评分与决策',
        'min_lines': 30,
        'keywords': ['综合分', '评分', '买入', '排除', 'F1', 'F2', '治理', '重点推荐'],
    },
    'Step 8': {
        'name': 'Step 8: 策略总结与关键观察',
        'min_lines': 20,
        'keywords': ['分仓', '建仓', '仓位', '观察点', '风险', '介入条件'],
    },
    'Step 9': {
        'name': 'Step 9: 数据合规声明',
        'min_lines': 10,
        'keywords': ['数据来源', '估算', '验证级别', 'L1', 'L2', 'L3', '合规'],
    },
}

Q3_FORBIDDEN = [
    (r'靠什么赚钱.*\?\s*\n\s*[Nn]ot provided|未提供|省略|跳过', '缺少"靠什么赚钱"分析'),
    (r'未来.*盈利.*\?\s*\n\s*[Nn]ot provided|未提供|省略|跳过', '缺少"未来盈利来源"分析'),
]


def extract_section(text: str, step_name: str) -> str:
    """提取指定Step的章节文本"""
    pattern = rf'##\s*{re.escape(step_name)}[：:].*?(?=##\s*Step\s*\d+(?:\.\d+)?[：:]|$)'
    match = re.search(pattern, text, re.DOTALL)
    return match.group(0) if match else ''


def check_step(text: str, step_name: str) -> dict:
    """检查单个Step的内容完整性"""
    std = STEP_STANDARDS[step_name]
    step_text = extract_section(text, step_name)

    # 如果没找到章节文本，可能是独立文件（直接检查整个文本）
    if not step_text:
        keyword_hits = sum(1 for kw in std['keywords'] if kw in text)
        if keyword_hits >= 2:
            step_text = text

    lines = step_text.split('\n') if step_text else []
    line_count = len(lines)

    # 关键词检查
    keywords_found = sum(1 for kw in std['keywords'] if kw in step_text)
    keywords_ok = keywords_found >= max(2, len(std['keywords']) // 2)

    # 禁止项
    forbidden = []
    for pattern, desc in Q3_FORBIDDEN:
        if re.search(pattern, step_text):
            forbidden.append(desc)

    passed = line_count >= std['min_lines'] and keywords_ok and not forbidden

    return {
        'name': std['name'],
        'line_count': line_count,
        'min_lines': std['min_lines'],
        'keywords_found': keywords_found,
        'keywords_total': len(std['keywords']),
        'forbidden': forbidden,
        'passed': passed,
        'text_found': bool(step_text),
    }


def print_step_report(step_name: str, result: dict) -> str:
    """打印单个Step的检查报告"""
    lines = []
    lines.append("=" * 60)
    lines.append(f"Q3 STEP GATE: {result['name']}")
    lines.append("=" * 60)

    if not result['text_found']:
        lines.append("[FAIL] Step文本未找到")
    else:
        lines.append(f"Lines: {result['line_count']} (min: {result['min_lines']})")
        lines.append(f"Keywords: {result['keywords_found']}/{result['keywords_total']}")
        lines.append("")
        icon = '[OK]' if result['line_count'] >= result['min_lines'] else '[FAIL]'
        lines.append(f"  {icon} line_count")
        icon = '[OK]' if result['keywords_found'] >= max(2, result['keywords_total'] // 2) else '[FAIL]'
        lines.append(f"  {icon} keywords")

    if result['forbidden']:
        lines.append("")
        lines.append("FORBIDDEN:")
        for item in result['forbidden']:
            lines.append(f"  [BAN] {item}")

    lines.append("")
    if result['passed']:
        lines.append("[PASS] Step检查通过")
    else:
        lines.append("[FAIL] Step检查未通过，需要重写")
    lines.append("=" * 60)

    return '\n'.join(lines)


# ========== 执行纪律检查函数 ==========

def has_web_search_evidence(text: str) -> bool:
    """检查是否有联网查询证据（SearchWeb/FetchURL/天眼查/企查查/搜索N次）"""
    evidence_patterns = [
        r'SearchWeb|FetchURL',
        r'天眼查',
        r'企查查',
        r'搜索\d+次',
        r'联网查询',
        r'实时数据',
        r'网页核实',
        r'浏览器核实',
    ]
    return any(re.search(p, text) for p in evidence_patterns)


def has_multi_round_review_evidence(text: str) -> bool:
    """检查是否有多轮复核/深度思考证据"""
    evidence_patterns = [
        r'多轮复核',
        r'深度思考',
        r'sequentialthinking',
        r'复核轮次',
        r'红队',
        r'Red\s*[Tt]eam',
        r'交叉复核',
        r'迭代审核',
    ]
    return any(re.search(p, text) for p in evidence_patterns)


def has_step_by_step_output_evidence(text: str) -> bool:
    """检查是否有分部输出证据（Step 0-9分段生成）"""
    evidence_patterns = [
        r'分部输出',
        r'分段生成',
        r'分步输出',
        r'逐[步段]生成',
        r'Step\s*\d+\s*完成',
        r'Step\s*\d+.*输出',
    ]
    if any(re.search(p, text) for p in evidence_patterns):
        return True
    # 或检查每个Step是否有明显的独立生成标记
    step_markers = 0
    for step in REQUIRED_STEPS:
        if re.search(rf'{re.escape(step)}.*?(?:输出|生成|完成)', text):
            step_markers += 1
    return step_markers >= 3


def has_red_team_audit_evidence(text: str) -> bool:
    """检查是否有反向审核/红队证据"""
    evidence_patterns = [
        r'红队',
        r'Red\s*[Tt]eam',
        r'反向审核',
        r'反向验证',
        r'对抗性审查',
    ]
    return any(re.search(p, text) for p in evidence_patterns)


def has_duplicate_profit_check(text: str) -> bool:
    """检查是否有利润重复计算检查"""
    step5_text = extract_section(text, 'Step 5')
    signals = ['重复', '去重', '不重复', '重叠', 'duplicate', '重复计算']
    return any(s in step5_text for s in signals)


def has_governance_audit_evidence(text: str) -> bool:
    """检查是否有F1-F6治理评分反向审核证据"""
    evidence_patterns = [
        r'F1.*F6.*审核',
        r'F1.*F6.*复核',
        r'治理.*审核',
        r'治理.*复核',
        r'治理评分.*验证',
    ]
    return any(re.search(p, text) for p in evidence_patterns)


def check_q3(report_path: str) -> dict:
    text = open(report_path, 'r', encoding='utf-8').read()
    lines = text.split('\n')

    results = {
        'file': Path(report_path).name,
        'total_lines': len(lines),
        'process_checks': {},
        'discipline_checks': {},
        'forbidden_found': [],
        'verdict': 'PENDING'
    }

    # === 过程质量检查 ===
    missing_steps = [step for step in REQUIRED_STEPS if step not in text]
    results['process_checks']['required_steps'] = len(missing_steps) == 0
    results['missing_steps'] = missing_steps

    # 数据合规声明
    results['process_checks']['compliance'] = '数据合规' in text or '数据来源' in text

    # audit_complete 标记
    results['process_checks']['audit_complete'] = '<audit_complete>' in text

    # === 执行纪律检查 ===
    results['discipline_checks']['web_search_evidence'] = has_web_search_evidence(text)
    results['discipline_checks']['multi_round_review'] = has_multi_round_review_evidence(text)
    results['discipline_checks']['step_by_step_output'] = has_step_by_step_output_evidence(text)
    results['discipline_checks']['red_team_audit'] = has_red_team_audit_evidence(text)
    results['discipline_checks']['duplicate_profit_check'] = has_duplicate_profit_check(text)
    results['discipline_checks']['governance_audit'] = has_governance_audit_evidence(text)

    # === 禁止项 ===
    for pattern, desc in Q3_FORBIDDEN:
        if re.search(pattern, text):
            results['forbidden_found'].append(desc)

    # === 简化评分逻辑 ===
    # FAIL = 强制Step缺失 或 禁止项触发 或 执行纪律缺失
    process_pass = all(results['process_checks'].values())
    discipline_pass = all(results['discipline_checks'].values())
    forbidden_pass = len(results['forbidden_found']) == 0

    if not process_pass or not discipline_pass or not forbidden_pass:
        results['verdict'] = 'FAIL'
    else:
        results['verdict'] = 'PASS'

    return results


def print_report(results: dict) -> str:
    lines = []
    lines.append("=" * 70)
    lines.append(f"Q3 STOCK PICKER GATE V2 PROCESS-QUALITY: {results['file']}")
    lines.append("=" * 70)
    lines.append(f"Total lines: {results['total_lines']}")
    lines.append("")

    # 过程质量检查
    lines.append("[过程质量检查]")
    if results.get('missing_steps'):
        lines.append("  [FAIL] 缺失强制Step:")
        for s in results['missing_steps']:
            lines.append(f"    - {s}")
    else:
        lines.append("  [OK] 强制Step完整")
    for check_name, check_val in results['process_checks'].items():
        if check_name == 'required_steps':
            continue
        icon = '[OK]' if check_val else '[FAIL]'
        lines.append(f"  {icon} {check_name}")
    lines.append("")

    # 执行纪律检查
    lines.append("[执行纪律检查]")
    discipline_labels = {
        'web_search_evidence': '联网查询证据 (SearchWeb/FetchURL/天眼查/企查查)',
        'multi_round_review': '多轮复核/深度思考证据',
        'step_by_step_output': '分部输出证据 (Step 0-9分段生成)',
        'red_team_audit': '反向审核/红队证据',
        'duplicate_profit_check': '利润重复计算检查',
        'governance_audit': 'F1-F6治理评分反向审核',
    }
    for check_name, check_val in results['discipline_checks'].items():
        icon = '[OK]' if check_val else '[FAIL]'
        label = discipline_labels.get(check_name, check_name)
        lines.append(f"  {icon} {label}")
    lines.append("")

    # 禁止项
    if results['forbidden_found']:
        lines.append("FORBIDDEN ITEMS FOUND:")
        for item in results['forbidden_found']:
            lines.append(f"  [BAN] {item}")
        lines.append("")

    # 结论
    lines.append(f"VERDICT: {results['verdict']}")
    lines.append("=" * 70)

    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description="Q3个股筛选质量门控")
    parser.add_argument("report", help="报告文件路径")
    parser.add_argument("--step", choices=list(STEP_STANDARDS.keys()),
                        help="检查单个Step（增量生成用）")
    args = parser.parse_args()

    if args.step:
        # 分Step检查
        text = open(args.report, 'r', encoding='utf-8').read()
        result = check_step(text, args.step)
        report = print_step_report(args.step, result)
        print(report)

        log_dir = Path("D:/StockAI/审计/quality_gates/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"q3_gate_step_{args.step}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write(report)

        sys.exit(0 if result['passed'] else 1)
    else:
        # 完整报告检查
        results = check_q3(args.report)
        report = print_report(results)
        print(report)

        log_dir = Path("D:/StockAI/审计/quality_gates/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"q3_gate_v2_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write(report)

        sys.exit(0 if results['verdict'] == 'PASS' else 1)


if __name__ == '__main__':
    main()
