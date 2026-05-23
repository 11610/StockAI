"""
Q3个股筛选质量门控
检查个股筛选报告是否满足标准模板要求
"""
import re
import sys
from pathlib import Path
from datetime import datetime

Q3_CONFIG = {
    'min_lines': 400,
    'min_candidates_deep': 3,    # Step 3财报深读≥3个候选
    'min_recommended': 2,         # 重点推荐≥2个标的
    'min_excluded': 5,            # 排除标的≥5个
    'min_observation_points': 5,  # 关键观察点≥5个
    'min_verified_data': 1,       # 推荐买入标的中，关键财务数据不能全部"待核实"
    'required_steps': [
        'Step 0', 'Step 1', 'Step 2', 'Step 3', 'Step 4',
        'Step 5', 'Step 6', 'Step 7', 'Step 8', 'Step 9',
    ],
}

Q3_FORBIDDEN = [
    (r'靠什么赚钱.*\?\s*\n\s*[Nn]ot provided|未提供|省略|跳过', '缺少"靠什么赚钱"分析'),
    (r'未来.*盈利.*\?\s*\n\s*[Nn]ot provided|未提供|省略|跳过', '缺少"未来盈利来源"分析'),
]


def check_q3(report_path: str) -> dict:
    text = open(report_path, 'r', encoding='utf-8').read()
    lines = text.split('\n')
    
    results = {
        'file': Path(report_path).name,
        'total_lines': len(lines),
        'checks': {},
        'forbidden_found': [],
        'score': 0,
        'max_score': 13,
        'verdict': 'PENDING'
    }
    
    # Check 1: 行数
    results['checks']['line_count'] = len(lines) >= Q3_CONFIG['min_lines']
    
    # Check 2: 强制步骤
    missing_steps = []
    for step in Q3_CONFIG['required_steps']:
        if step not in text:
            missing_steps.append(step)
    results['checks']['required_steps'] = len(missing_steps) == 0
    results['missing_steps'] = missing_steps
    
    # Check 3: Step 0 BOM拆解
    has_bom = bool(re.search(r'BOM|供应链|第一层|第二层|第三层|终端需求', text))
    results['checks']['bom_analysis'] = has_bom
    
    # Check 4: Step 0 四要素筛选
    has_four_elements = bool(re.search(r'趋势很大|公司很小|位置关键|市场未理解', text))
    results['checks']['four_elements'] = has_four_elements
    
    # Check 5: Step 1 A轨/B轨
    has_tracks = bool(re.search(r'A轨|B轨|跟涨确认|蓄势待发', text))
    results['checks']['ab_tracks'] = has_tracks
    
    # Check 6: Step 3 财报深读候选数量
    # 匹配 "3.X 标的名" 或 "### 3.X 标的名" 或 "#### 标的名"
    candidate_pattern = re.compile(r'(?:#{2,4}\s+\d+\.\d+|#{2,4})\s*[^#\n]*?（\d{6}）')
    candidate_matches = candidate_pattern.findall(text)
    results['checks']['candidate_deep'] = len(candidate_matches) >= Q3_CONFIG['min_candidates_deep']
    results['candidate_count'] = len(candidate_matches)
    
    # Check 7: Step 3 "靠什么赚钱"
    has_what_earns = bool(re.search(r'靠什么赚钱|公司靠什么|主营业务|核心业务', text))
    results['checks']['what_earns'] = has_what_earns
    
    # Check 8: Step 4 故事可持续性
    has_story = bool(re.search(r'故事可持续性|可持续性|机构.*增持|赛道.*时长', text))
    results['checks']['story_sustainability'] = has_story
    
    # Check 9: Step 5 1年/3年/5年利润预测
    has_forecast = bool(re.search(r'1年.*净利|3年.*净利|5年.*净利|2027E|2029E|2031E', text))
    results['checks']['profit_forecast'] = has_forecast
    
    # Check 10: Step 7 重点推荐
    recommended_pattern = re.compile(r'重点推荐|【[^】]+】.*（[AB]轨）')
    rec_matches = recommended_pattern.findall(text)
    results['checks']['recommended_count'] = len(rec_matches) >= Q3_CONFIG['min_recommended']
    results['recommended_count'] = len(rec_matches)
    
    # Check 11: Step 8 关键观察点
    observation_pattern = re.compile(r'(?:关键观察|观察点|明日观察)')
    obs_matches = observation_pattern.findall(text)
    # 检查是否有列表项
    obs_list = re.findall(r'^\s*(?:\d+\.|[-*])\s+.{10,}', text, re.MULTILINE)
    results['checks']['observation_points'] = len(obs_list) >= Q3_CONFIG['min_observation_points']
    results['observation_count'] = len(obs_list)
    
    # Check 12: 数据合规声明
    results['checks']['compliance'] = '数据合规' in text or '数据来源' in text
    
    # Check 13: 推荐买入标的是否有"待核实"的关键数据
    # 找出"强烈买入"或"买入"的标的，检查其附近是否有"待核实""待确认"标注
    buy_sections = re.findall(
        r'(?:强烈买入|买入).*?(?=##|###|####|【|被排除|排除标的|$)',
        text, re.DOTALL
    )
    unverified_in_buy = 0
    for section in buy_sections:
        if re.search(r'待核实|待确认|需核实|需确认|未核实|未确认', section):
            unverified_in_buy += 1
    # 允许最多1个推荐标的有待核实数据，超过则警告
    results['checks']['verified_data'] = unverified_in_buy <= 1
    results['unverified_in_buy'] = unverified_in_buy
    
    # 禁止项
    for pattern, desc in Q3_FORBIDDEN:
        if re.search(pattern, text):
            results['forbidden_found'].append(desc)
    
    # 评分
    score = sum([
        results['checks']['line_count'],
        results['checks']['required_steps'],
        results['checks']['bom_analysis'],
        results['checks']['four_elements'],
        results['checks']['ab_tracks'],
        results['checks']['candidate_deep'],
        results['checks']['what_earns'],
        results['checks']['story_sustainability'],
        results['checks']['profit_forecast'],
        results['checks']['recommended_count'],
        results['checks']['observation_points'],
        results['checks']['compliance'],
        results['checks']['verified_data'],
    ])
    results['score'] = score
    
    if score < 7 or results['forbidden_found']:
        results['verdict'] = 'FAIL'
    elif score < 10:
        results['verdict'] = 'WARNING'
    else:
        results['verdict'] = 'PASS'
    
    return results


def print_report(results: dict) -> str:
    lines = []
    lines.append("=" * 60)
    lines.append(f"Q3 STOCK PICKER GATE: {results['file']}")
    lines.append("=" * 60)
    
    lines.append(f"Total lines: {results['total_lines']} (min: {Q3_CONFIG['min_lines']})")
    lines.append(f"Candidates deep analysis: {results.get('candidate_count', 0)} (min: {Q3_CONFIG['min_candidates_deep']})")
    lines.append(f"Recommended details: {results.get('recommended_count', 0)} (min: {Q3_CONFIG['min_recommended']})")
    lines.append(f"Observation points: {results.get('observation_count', 0)} (min: {Q3_CONFIG['min_observation_points']})")
    lines.append(f"Unverified data in buy-rec: {results.get('unverified_in_buy', 0)} (max allowed: 1)")
    lines.append("")
    
    if results.get('missing_steps'):
        lines.append("MISSING STEPS:")
        for s in results['missing_steps']:
            lines.append(f"  [MISS] {s}")
        lines.append("")
    
    for check, passed in results['checks'].items():
        icon = '[OK]' if passed else '[FAIL]'
        lines.append(f"  {icon} {check}")
    
    if results['forbidden_found']:
        lines.append("")
        lines.append("FORBIDDEN ITEMS FOUND:")
        for item in results['forbidden_found']:
            lines.append(f"  [BAN] {item}")
    
    lines.append("")
    lines.append(f"SCORE: {results['score']}/{results['max_score']}")
    lines.append(f"VERDICT: {results['verdict']}")
    lines.append("=" * 60)
    
    return '\n'.join(lines)


def main():
    if len(sys.argv) < 2:
        print("Usage: python q3_stock_gate.py <stock_report_file>")
        sys.exit(1)
    
    report_path = sys.argv[1]
    results = check_q3(report_path)
    
    report = print_report(results)
    print(report)
    
    log_dir = Path("D:/StockAI/审计/quality_gates/logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"q3_gate_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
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
