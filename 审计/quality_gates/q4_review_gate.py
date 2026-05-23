"""
Q4 个股风险审核报告质量门控
检查审计报告是否覆盖了所有候选股、是否有深度分析
"""
import re
import sys
from pathlib import Path
from datetime import datetime

Q4_GATE_CONFIG = {
    'min_lines': 200,           # 至少200行（5/18范例347行）
    'min_candidates_checked': 2, # 至少审核2只候选股（不能只有1只）
    'min_stage2_modules': 5,    # Stage2至少5个模块（事实锚定/因果链/情景建模/红队/决策矩阵）
    'min_red_team_per_stock': 3, # 每只进入Stage2的股票红队≥3条
    'min_risk_warnings': 3,     # 风险警告≥3条
}


def count_candidates_checked(text: str) -> int:
    """统计审核了多少只候选股"""
    # 匹配 Stage1 中逐个候选股的标题格式
    patterns = [
        r'###\s*\d+\.\d+\s*[^\n]*(?:688|300|600|000|001)\d{3}',  # 2.1 标的（代码）
        r'###\s*[^\n]*(?:688|300|600|000|001)\d{3}[^\n]*',       # ### 标的（代码）
        r'\*\*[^*]*(?:688|300|600|000|001)\d{3}[^*]*\*\*',       # **标的（代码）**
    ]
    candidates = set()
    for p in patterns:
        for m in re.finditer(p, text):
            code_match = re.search(r'(60[01358]|00[0123]|30[013]|68[89])\d{3}', m.group(0))
            if code_match:
                candidates.add(code_match.group(0))
    return len(candidates)


def has_self_check(text: str) -> bool:
    """检查是否有会话启动自检"""
    return bool(re.search(r'自检|前置依赖|检查项.*状态|启动自检', text))


def has_q3_q4_deviation(text: str) -> bool:
    """检查是否有Q3预估 vs Q4核实的数据偏差对比"""
    return bool(re.search(r'Q3.*(?:预估|预计|假设).*Q4.*(?:核实|确认|查证)', text, re.DOTALL)) or \
           bool(re.search(r'数据偏差|预估偏差|偏差.*核实|核实.*偏差', text))


def has_data_reflection(text: str) -> bool:
    """检查是否有数据质量反思与流程改进建议"""
    return bool(re.search(r'反思|改进建议|流程改进|根因分析|偏差总结', text))


def count_stage2_modules(text: str) -> int:
    """统计Stage2模块数量"""
    modules = ['事实锚定', '因果链', '情景建模', '情景区间', '红队对抗', '红队', '决策矩阵']
    found = 0
    for m in modules:
        if m in text:
            found += 1
    # 去重：事实锚定/因果链/情景/红队/决策 = 5个核心
    has_anchor = '事实锚定' in text
    has_causal = '因果链' in text
    has_scenario = '情景' in text or '情景区间' in text
    has_redteam = '红队' in text
    has_decision = '决策矩阵' in text or '决策' in text
    return sum([has_anchor, has_causal, has_scenario, has_redteam, has_decision])


def count_red_team_items(text: str) -> int:
    """统计红队对抗条目数"""
    # 匹配 1. **技术面**：... 2. **估值**：... 3. **市场结构**：...
    red_team_section = re.search(r'红队对抗.*?(?=##|模块五|决策矩阵|$)', text, re.DOTALL)
    if red_team_section:
        section = red_team_section.group(0)
        items = re.findall(r'^\s*\d+[\.\)]\s*\*?\*?[^\n]+', section, re.MULTILINE)
        return len(items)
    # 备选：直接数 "技术面/估值/基本面/市场结构/资金面" 等关键词
    red_keywords = ['技术面', '估值', '基本面', '市场结构', '资金面', '政策面', '流动性']
    count = 0
    for kw in red_keywords:
        if kw in text:
            count += 1
    return count


def count_risk_warnings(text: str) -> int:
    """统计风险警告条数"""
    warnings = re.findall(r'[⚠️!]\s*风险|警告|警示|注意', text)
    return len(warnings)


def has_conclusion_table(text: str) -> bool:
    """检查是否有最终审核结论汇总表"""
    return bool(re.search(r'最终.*结论|审核结论.*汇总|汇总.*审核', text))


def has_compliance(text: str) -> bool:
    """检查是否有数据合规声明"""
    return bool(re.search(r'数据合规|合规声明|免责声明', text))


def check_q4_report(report_path: str) -> dict:
    text = open(report_path, 'r', encoding='utf-8').read()
    lines = text.split('\n')
    
    results = {
        'file': Path(report_path).name,
        'total_lines': len(lines),
        'checks': {},
        'score': 0,
        'max_score': 10,
        'verdict': 'PENDING'
    }
    
    # Check 1: 行数
    results['checks']['line_count'] = len(lines) >= Q4_GATE_CONFIG['min_lines']
    
    # Check 2: 会话启动自检
    results['checks']['self_check'] = has_self_check(text)
    
    # Check 3: 审核候选股数量
    candidate_count = count_candidates_checked(text)
    results['checks']['candidate_count'] = candidate_count >= Q4_GATE_CONFIG['min_candidates_checked']
    results['candidates_found'] = candidate_count
    
    # Check 4: Stage2模块完整
    module_count = count_stage2_modules(text)
    results['checks']['stage2_modules'] = module_count >= Q4_GATE_CONFIG['min_stage2_modules']
    results['modules_found'] = module_count
    
    # Check 5: Q3 vs Q4数据偏差
    results['checks']['q3_q4_deviation'] = has_q3_q4_deviation(text)
    
    # Check 6: 数据质量反思
    results['checks']['data_reflection'] = has_data_reflection(text)
    
    # Check 7: 红队对抗
    red_team_count = count_red_team_items(text)
    results['checks']['red_team'] = red_team_count >= Q4_GATE_CONFIG['min_red_team_per_stock']
    results['red_team_found'] = red_team_count
    
    # Check 8: 风险警告
    warning_count = count_risk_warnings(text)
    results['checks']['risk_warnings'] = warning_count >= Q4_GATE_CONFIG['min_risk_warnings']
    results['warnings_found'] = warning_count
    
    # Check 9: 结论汇总表
    results['checks']['conclusion_table'] = has_conclusion_table(text)
    
    # Check 10: 合规声明
    results['checks']['compliance'] = has_compliance(text)
    
    # 计算评分
    score = sum(results['checks'].values())
    results['score'] = score
    
    # 判定
    if score < 7:
        results['verdict'] = 'FAIL'
    elif score < 9:
        results['verdict'] = 'WARNING'
    else:
        results['verdict'] = 'PASS'
    
    return results


def print_report(results: dict) -> str:
    lines = []
    lines.append("=" * 60)
    lines.append(f"Q4 REVIEW GATE: {results['file']}")
    lines.append("=" * 60)
    
    lines.append(f"Total lines: {results['total_lines']} (min: {Q4_GATE_CONFIG['min_lines']})")
    lines.append(f"Candidates checked: {results.get('candidates_found', 0)} (min: {Q4_GATE_CONFIG['min_candidates_checked']})")
    lines.append(f"Stage2 modules: {results.get('modules_found', 0)} (min: {Q4_GATE_CONFIG['min_stage2_modules']})")
    lines.append(f"Red team items: {results.get('red_team_found', 0)} (min: {Q4_GATE_CONFIG['min_red_team_per_stock']})")
    lines.append(f"Risk warnings: {results.get('warnings_found', 0)} (min: {Q4_GATE_CONFIG['min_risk_warnings']})")
    lines.append("")
    
    for check, passed in results['checks'].items():
        icon = '[OK]' if passed else '[FAIL]'
        lines.append(f"  {icon} {check}")
    
    lines.append("")
    lines.append(f"SCORE: {results['score']}/{results['max_score']}")
    lines.append(f"VERDICT: {results['verdict']}")
    lines.append("=" * 60)
    
    return '\n'.join(lines)


def main():
    if len(sys.argv) < 2:
        print("Usage: python q4_review_gate.py <q4_review_report>")
        sys.exit(1)
    
    report_path = sys.argv[1]
    results = check_q4_report(report_path)
    
    report = print_report(results)
    print(report)
    
    log_dir = Path("D:/StockAI/审计/quality_gates/logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"q4_gate_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    with open(log_path, 'w', encoding='utf-8') as f:
        f.write(report)
    
    if results['verdict'] == 'FAIL':
        sys.exit(1)
    elif results['verdict'] == 'WARNING':
        sys.exit(2)
    else:
        sys.exit(0)


if __name__ == '__main__':
    main()
