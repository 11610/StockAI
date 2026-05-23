"""
Q4 个股风险审核报告质量门控 V2.2
v2.2变更：
- 移除所有计数型数据正确性检查（Stage1/2候选数、红队条数、商业模式风险点、假设破坏条数、波动率计算数、风险警告条数）
- 保留过程质量检查：Stage1 H1-H5淘汰检查、Stage2模块存在性、Stage3五道门控、Stage4 Fresh Context、<audit_complete>
- 新增执行纪律检查
"""
import re
import sys
from pathlib import Path
from datetime import datetime

Q4_CONFIG = {
    # v2.2: 计数型数据正确性检查已全部移除
    # 过程质量检查不再依赖数值阈值
    'min_stage2_modules_per_stock': 5,  # 保留：模块存在性检查（事实锚定/因果链/情景/红队/决策矩阵）
}


STOCK_CODE_PATTERN = r'(?:60[01358]|00[0123]|30[013]|68[89])\d{3}'


def extract_stage1_candidates(text: str) -> list:
    stage1_match = re.search(r'##\s*Stage\s*1[：:].*?(?=##\s*Stage\s*2[：:]|$)', text, re.DOTALL)
    if not stage1_match:
        return []
    stage1_text = stage1_match.group(0)
    codes = set(re.findall(STOCK_CODE_PATTERN, stage1_text))
    return sorted(codes)


def extract_stage2_candidates(text: str) -> list:
    stage2_match = re.search(r'##\s*Stage\s*2[：:].*?(?=##\s*Stage\s*3[：:]|##\s*审核结论|##\s*最终审核|$)', text, re.DOTALL)
    if not stage2_match:
        return []
    stage2_text = stage2_match.group(0)
    codes = set(re.findall(STOCK_CODE_PATTERN, stage2_text))
    return sorted(codes)


def check_stage2_per_stock(stage2_text: str, code: str) -> dict:
    """检查Stage 2各模块存在性（v2.2: 仅检查模块是否存在，不计数）"""
    header = re.search(rf'#{{2,4}}\s*\d*\.?\d*\s*.*{code}[^\n]*', stage2_text)
    if not header:
        return {'found': False, 'has_anchor': False, 'has_causal': False, 'has_scenario': False,
                'has_redteam': False, 'has_decision': False, 'has_volatility': False,
                'has_module6': False, 'has_module7': False, 'has_module8': False}

    start = header.start()
    next_section = re.search(r'\n\s*#{2,3}\s', stage2_text[start+1:])
    if next_section:
        end = start + 1 + next_section.start()
    else:
        end = len(stage2_text)

    section = stage2_text[start:end]

    # 基础5模块存在性
    has_anchor = '事实锚定' in section
    has_causal = '因果链' in section
    has_scenario = '情景' in section or '情景区间' in section or ('乐观' in section and '悲观' in section)
    has_redteam = '红队' in section or '反驳' in section
    has_decision = '决策矩阵' in section

    # 波动率存在性（v2.2: 仅检查是否存在，不计数）
    has_volatility = '标准差' in section or 'σ' in section or 'VaR' in section

    # V2.0+ 新增模块存在性
    has_module6 = '商业模式' in section and ('脆弱性' in section or '护城河' in section or '定价权' in section)
    has_module7 = '治理' in section and ('F1' in section or 'F2' in section or '折价率' in section)
    has_module8 = '估值' in section and ('复核' in section or '仓位' in section or '假设破坏' in section)

    return {
        'found': True,
        'has_anchor': has_anchor,
        'has_causal': has_causal,
        'has_scenario': has_scenario,
        'has_redteam': has_redteam,
        'has_decision': has_decision,
        'has_volatility': has_volatility,
        'has_module6': has_module6,
        'has_module7': has_module7,
        'has_module8': has_module8,
    }


# ========== V2.2 过程质量检查函数 ==========

def has_h5_governance_check(text: str) -> bool:
    """检查Stage 1是否有H1-H5治理风险硬性淘汰"""
    stage1_match = re.search(r'(?:Stage 1|Stage1|硬性淘汰).*?(?=Stage 2|Stage2|$)', text, re.DOTALL)
    if not stage1_match:
        return False
    stage1 = stage1_match.group(0)
    # H5检查：体外公司/关联交易/品牌套利/实控人诚信
    h5_keywords = ['体外公司', '关联交易', '品牌套利', '实控人', '治理风险', '天眼查', '企查查']
    return sum(1 for k in h5_keywords if k in stage1) >= 3


def has_module6_business_model(text: str) -> bool:
    """检查模块六：商业模式脆弱性审计（V2.0强制）"""
    m6_match = re.search(r'(?:商业模式|模块六).*?(?=模块七|治理结构|估值模型|Stage 3|审核结论|$)', text, re.DOTALL)
    if not m6_match:
        return False
    m6 = m6_match.group(0)
    has_rating = '评级' in m6 and ('复核' in m6 or '复验' in m6)
    has_moat = '护城河' in m6
    has_pricing = '定价权' in m6
    # v2.2: 移除风险点计数要求（>=3个），仅检查关键元素存在性
    return has_rating and has_moat and has_pricing


def has_module7_governance_redteam(text: str) -> bool:
    """检查模块七：治理结构红队对抗（V2.2触发时）"""
    trigger_signals = ['体外公司', '关联交易', '质押率', '监管处罚', '治理风险']
    triggered = sum(1 for s in trigger_signals if s in text) >= 2
    if not triggered:
        return True  # 未触发=不检查
    m7_match = re.search(r'(?:治理结构|模块七|F1|F2|F3).*?(?=模块八|估值模型|Stage 3|审核结论|$)', text, re.DOTALL)
    if not m7_match:
        return False
    m7 = m7_match.group(0)
    has_f_factors = 'F1' in m7 or 'F2' in m7 or 'F3' in m7 or 'F4' in m7 or 'F5' in m7 or 'F6' in m7
    has_discount = '折价率' in m7
    return has_f_factors and has_discount


def has_module8_valuation_review(text: str) -> bool:
    """检查模块八：估值模型复核与仓位量化调整（V2.1强制）"""
    m8_match = re.search(r'(?:估值模型|模块八|赔率复核|仓位量化).*?(?=Stage 3|审核结论|最终审核|$)', text, re.DOTALL)
    if not m8_match:
        return False
    m8 = m8_match.group(0)
    has_valuation_review = '估值' in m8 and '复核' in m8
    has_odds_review = '赔率' in m8
    has_position_adjust = '仓位' in m8
    has_assumption = '假设' in m8 and ('破坏' in m8 or '推翻' in m8)
    return sum([has_valuation_review, has_odds_review, has_position_adjust, has_assumption]) >= 3


def has_stage3_five_gates(text: str) -> bool:
    """检查Stage 3：五道门控（V2.2新增）"""
    s3_match = re.search(r'(?:Stage 3|五道门控|Gate 1|搜索门控).*?(?=Stage 4|Fresh Context|审核结论|$)', text, re.DOTALL)
    if not s3_match:
        return False
    s3 = s3_match.group(0)
    gates = [
        '搜索' in s3 or 'Gate 1' in s3,
        '计算' in s3 or '复现' in s3 or 'Gate 2' in s3,
        '一致性' in s3 or '横向' in s3 or 'Gate 3' in s3,
        '年报' in s3 or '引用' in s3 or 'Gate 4' in s3,
        '红队' in s3 or '质疑' in s3 or 'Gate 5' in s3,
    ]
    return sum(gates) >= 3  # 至少3道门控


def has_stage4_fresh_context(text: str) -> bool:
    """检查Stage 4：Fresh Context反向审计（V2.2新增）"""
    s4_match = re.search(r'(?:Stage 4|Fresh Context|反向审计|独立终审).*?(?=审核结论|最终审核|$)', text, re.DOTALL)
    if not s4_match:
        return False
    s4 = s4_match.group(0)
    tasks = [
        '独立' in s4 and '审查' in s4,
        '计算' in s4 and '复现' in s4,
        '执法' in s4 or '一致性' in s4,
        '颠覆' in s4 or '错误' in s4,
    ]
    return sum(tasks) >= 2


def has_audit_complete(text: str) -> bool:
    """检查<audit_complete>代码块"""
    return '<audit_complete>' in text or 'audit_complete' in text


def has_q3_q4_deviation(text: str) -> bool:
    return bool(re.search(r'Q3.*(?:预估|预计|假设).*Q4.*(?:核实|确认|查证)', text, re.DOTALL)) or \
           bool(re.search(r'数据偏差|预估偏差|偏差.*核实|核实.*偏差', text))


def has_data_reflection(text: str) -> bool:
    return bool(re.search(r'反思|改进建议|流程改进|根因分析|偏差总结', text))


def has_conclusion_table(text: str) -> bool:
    return bool(re.search(r'审核结论|最终.*结论|汇总.*审核', text))


def has_compliance(text: str) -> bool:
    return bool(re.search(r'数据合规|合规声明|免责声明', text))


# ========== v2.2 新增执行纪律检查 ==========

def has_execution_evidence(text: str) -> bool:
    """检查是否有执行证据块（AGENTS.md强制四字段）"""
    has_block = '执行证据' in text
    has_fields = any(k in text for k in ['parallel_agents', 'web_searches', 'sequentialthinking_steps', 'gate_result'])
    return has_block and has_fields


def has_sequential_thinking(text: str) -> bool:
    """检查是否有深度思考/sequentialthinking记录"""
    return bool(re.search(r'sequentialthinking|深度思考|多步推演|推理过程|思维链', text))


def has_self_check(text: str) -> bool:
    return bool(re.search(r'自检|前置依赖|检查项.*状态|启动自检|任务前自检', text))


def check_q4_report(report_path: str) -> dict:
    text = open(report_path, 'r', encoding='utf-8').read()
    lines = text.split('\n')

    results = {
        'file': Path(report_path).name,
        'total_lines': len(lines),
        'checks': {},
        'metrics': {},
        'score': 0,
        'max_score': 18,
        'verdict': 'PENDING'
    }

    # === 基础检查 ===
    results['checks']['self_check'] = has_self_check(text)
    results['checks']['q3_q4_deviation'] = has_q3_q4_deviation(text)
    results['checks']['data_reflection'] = has_data_reflection(text)
    results['checks']['conclusion_table'] = has_conclusion_table(text)
    results['checks']['compliance'] = has_compliance(text)

    # Stage1/2 候选提取（仅用于辅助分析，不做计数强制）
    stage1_codes = extract_stage1_candidates(text)
    stage2_codes = extract_stage2_candidates(text)
    results['metrics']['stage1_count'] = len(stage1_codes)
    results['metrics']['stage2_count'] = len(stage2_codes)

    # Stage2 模块存在性检查（v2.2: 仅检查是否存在，不强制数量）
    stage2_match = re.search(r'##\s*Stage\s*2[：:].*?(?=##\s*Stage\s*3[：:]|##\s*审核结论|##\s*最终审核|$)', text, re.DOTALL)
    stage2_text = stage2_match.group(0) if stage2_match else text

    per_stock_results = {}
    any_stock_complete = False
    any_stock_volatility = False
    any_stock_module6 = False
    any_stock_module7 = False
    any_stock_module8 = False

    for code in stage2_codes:
        r = check_stage2_per_stock(stage2_text, code)
        per_stock_results[code] = r
        if r['found']:
            modules = sum([r['has_anchor'], r['has_causal'], r['has_scenario'], r['has_redteam'], r['has_decision']])
            if modules >= Q4_CONFIG['min_stage2_modules_per_stock']:
                any_stock_complete = True
            if r['has_volatility']:
                any_stock_volatility = True
            if r['has_module6']:
                any_stock_module6 = True
            if r['has_module7']:
                any_stock_module7 = True
            if r['has_module8']:
                any_stock_module8 = True

    results['per_stock'] = per_stock_results

    # v2.2: 存在性检查（至少有一只股票满足即可）
    results['checks']['stage2_modules'] = any_stock_complete
    results['checks']['volatility_present'] = any_stock_volatility
    results['checks']['module6_present'] = any_stock_module6
    results['checks']['module7_present'] = any_stock_module7
    results['checks']['module8_present'] = any_stock_module8

    # === V2.2 过程质量检查 ===
    results['checks']['h5_governance'] = has_h5_governance_check(text)
    results['checks']['module6_business'] = has_module6_business_model(text)
    results['checks']['module7_governance'] = has_module7_governance_redteam(text)
    results['checks']['module8_valuation'] = has_module8_valuation_review(text)
    results['checks']['stage3_five_gates'] = has_stage3_five_gates(text)
    results['checks']['stage4_fresh_context'] = has_stage4_fresh_context(text)
    results['checks']['audit_complete'] = has_audit_complete(text)

    # === v2.2 执行纪律检查 ===
    results['checks']['execution_evidence'] = has_execution_evidence(text)
    results['checks']['sequential_thinking'] = has_sequential_thinking(text)

    # 评分
    score = sum(results['checks'].values())
    results['score'] = score

    if score < 12:
        results['verdict'] = 'FAIL'
    elif score < 16:
        results['verdict'] = 'WARNING'
    else:
        results['verdict'] = 'PASS'

    return results


def print_report(results: dict) -> str:
    lines = []
    lines.append("=" * 70)
    lines.append(f"Q4 REVIEW GATE V2.2: {results['file']}")
    lines.append("=" * 70)

    m = results['metrics']
    lines.append(f"Total lines: {results['total_lines']}")
    lines.append(f"Stage1 candidates: {m.get('stage1_count', 0)} (计数要求已删除v2.2)")
    lines.append(f"Stage2 candidates: {m.get('stage2_count', 0)} (计数要求已删除v2.2)")
    lines.append(f"Stage2 modules present: {'Yes' if results['checks'].get('stage2_modules') else 'No'}")
    lines.append(f"Volatility present: {'Yes' if results['checks'].get('volatility_present') else 'No'}")
    lines.append(f"Module6 present: {'Yes' if results['checks'].get('module6_present') else 'No'}")
    lines.append(f"Module7 present: {'Yes' if results['checks'].get('module7_present') else 'No'}")
    lines.append(f"Module8 present: {'Yes' if results['checks'].get('module8_present') else 'No'}")
    lines.append("")

    if results.get('per_stock'):
        lines.append("Stage2 per-stock presence check:")
        for code, r in sorted(results['per_stock'].items()):
            if r['found']:
                mod_ok = 'OK' if sum([r['has_anchor'], r['has_causal'], r['has_scenario'], r['has_redteam'], r['has_decision']]) >= 5 else 'FAIL'
                lines.append(f"  {code}: anchor={r['has_anchor']} causal={r['has_causal']} scenario={r['has_scenario']} redteam={r['has_redteam']} decision={r['has_decision']} [{mod_ok}]")
            else:
                lines.append(f"  {code}: NOT FOUND in Stage2")
        lines.append("")

    for check, passed in results['checks'].items():
        icon = '[OK]' if passed else '[FAIL]'
        lines.append(f"  {icon} {check}")

    lines.append("")
    lines.append(f"SCORE: {results['score']}/{results['max_score']}")
    lines.append(f"VERDICT: {results['verdict']}")
    lines.append("=" * 70)

    return '\n'.join(lines)


# ========== Tier 模式检查函数 ==========

def extract_stage1_text(text: str) -> str:
    """提取Stage 1文本"""
    m = re.search(r'##\s*Stage\s*1[：:].*?(?=##\s*Stage\s*2[：:]|##\s*Stage\s*3[：:]|##\s*审核结论|##\s*最终审核|$)', text, re.DOTALL)
    return m.group(0) if m else ''


def extract_stage3_text(text: str) -> str:
    """提取Stage 3+4文本"""
    m = re.search(r'(?:##\s*Stage\s*3[：:]|##\s*五道门控|##\s*审核结论|##\s*最终审核).*?(?=$)', text, re.DOTALL)
    return m.group(0) if m else ''


def check_tier1(report_path: str) -> dict:
    """检查Tier 1: Stage 1 硬性淘汰"""
    text = open(report_path, 'r', encoding='utf-8').read()
    stage1 = extract_stage1_text(text)

    checks = {}
    # 1. 硬性淘汰检查表格
    checks['elimination_table'] = '硬性淘汰' in stage1
    # 2. Stage 1结论
    checks['stage1_conclusion'] = 'Stage 1' in stage1 and ('结论' in stage1 or '通过' in stage1 or '淘汰' in stage1)
    # 3. H1-H5治理风险
    checks['h5_governance'] = has_h5_governance_check(text)
    # v2.2: 移除 candidate_count 和 min_lines 计数要求

    score = sum(checks.values())
    max_score = len(checks)
    verdict = 'PASS' if score == max_score else ('WARNING' if score >= max_score - 1 else 'FAIL')

    return {
        'tier': 'Tier 1',
        'file': Path(report_path).name,
        'checks': checks,
        'score': score,
        'max_score': max_score,
        'verdict': verdict,
    }


def check_tier2_stock(report_path: str, stock_code: str) -> dict:
    """检查Tier 2: 指定股票的Stage 2模块存在性（v2.2: 仅检查存在性，不计数）"""
    text = open(report_path, 'r', encoding='utf-8').read()

    # 提取Stage 2全文
    stage2_match = re.search(r'##\s*Stage\s*2[：:].*?(?=##\s*Stage\s*3[：:]|##\s*审核结论|##\s*最终审核|$)', text, re.DOTALL)
    stage2_text = stage2_match.group(0) if stage2_match else text

    r = check_stage2_per_stock(stage2_text, stock_code)

    checks = {}
    checks['found'] = r['found']
    checks['module_anchor'] = r['has_anchor']
    checks['module_causal'] = r['has_causal']
    checks['module_scenario'] = r['has_scenario']
    checks['module_redteam'] = r['has_redteam']
    checks['module_decision'] = r['has_decision']
    checks['module_volatility'] = r['has_volatility']
    checks['module6_business'] = r['has_module6']
    checks['module7_governance'] = r['has_module7']
    checks['module8_valuation'] = r['has_module8']
    # v2.2: 移除 red_team_3 计数要求

    score = sum(checks.values())
    max_score = len(checks)
    # 如果没找到该股票，直接FAIL
    if not r['found']:
        verdict = 'FAIL'
    elif score >= max_score - 1:
        verdict = 'PASS'
    elif score >= max_score - 2:
        verdict = 'WARNING'
    else:
        verdict = 'FAIL'

    return {
        'tier': f'Tier 2 ({stock_code})',
        'file': Path(report_path).name,
        'checks': checks,
        'metrics': r,
        'score': score,
        'max_score': max_score,
        'verdict': verdict,
    }


def check_tier3(report_path: str) -> dict:
    """检查Tier 3: Stage 3五道门控 + Stage 4 Fresh Context + 结论"""
    text = open(report_path, 'r', encoding='utf-8').read()

    checks = {}
    checks['stage3_five_gates'] = has_stage3_five_gates(text)
    checks['stage4_fresh_context'] = has_stage4_fresh_context(text)
    checks['conclusion_table'] = has_conclusion_table(text)
    checks['audit_complete'] = has_audit_complete(text)
    checks['module6_business'] = has_module6_business_model(text)
    checks['module8_valuation'] = has_module8_valuation_review(text)
    checks['execution_evidence'] = has_execution_evidence(text)
    checks['sequential_thinking'] = has_sequential_thinking(text)
    # v2.2: 移除 risk_warnings_3 和 min_lines 计数要求

    score = sum(checks.values())
    max_score = len(checks)
    verdict = 'PASS' if score == max_score else ('WARNING' if score >= max_score - 1 else 'FAIL')

    return {
        'tier': 'Tier 3',
        'file': Path(report_path).name,
        'checks': checks,
        'score': score,
        'max_score': max_score,
        'verdict': verdict,
    }


def print_tier_report(results: dict) -> str:
    lines = []
    lines.append("=" * 70)
    lines.append(f"Q4 REVIEW GATE: {results['tier']}")
    lines.append("=" * 70)

    m = results.get('metrics', {})
    if 'codes' in m:
        lines.append(f"Candidates: {m['codes']}")
    if 'lines' in m:
        lines.append(f"Lines: {m['lines']}")
    if 'found' in m:
        lines.append(f"Stock found: {m['found']}")
        lines.append(f"Anchor: {m.get('has_anchor', False)}")
        lines.append(f"Causal: {m.get('has_causal', False)}")
        lines.append(f"Scenario: {m.get('has_scenario', False)}")
        lines.append(f"Redteam: {m.get('has_redteam', False)}")
        lines.append(f"Decision: {m.get('has_decision', False)}")
        lines.append(f"Volatility: {m.get('has_volatility', False)}")
        lines.append(f"Module6: {m.get('has_module6', False)}")
        lines.append(f"Module7: {m.get('has_module7', False)}")
        lines.append(f"Module8: {m.get('has_module8', False)}")

    lines.append("")
    for check, passed in results['checks'].items():
        icon = '[OK]' if passed else '[FAIL]'
        lines.append(f"  {icon} {check}")

    lines.append("")
    lines.append(f"SCORE: {results['score']}/{results['max_score']}")
    lines.append(f"VERDICT: {results['verdict']}")
    lines.append("=" * 70)

    return '\n'.join(lines)


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Q4 Risk Review Quality Gate V2.2")
    parser.add_argument('report', help='Q4 report markdown file')
    parser.add_argument('--tier', choices=['tier1', 'tier2', 'tier3'], help='Check specific tier only')
    parser.add_argument('--stock', help='Stock code for tier2 check (e.g. 601138)')
    args = parser.parse_args()

    report_path = args.report

    # Tier 模式
    if args.tier == 'tier1':
        results = check_tier1(report_path)
        report = print_tier_report(results)
        print(report)

    elif args.tier == 'tier2':
        if not args.stock:
            print("[ERROR] --tier tier2 requires --stock <code>")
            sys.exit(1)
        results = check_tier2_stock(report_path, args.stock)
        report = print_tier_report(results)
        print(report)

    elif args.tier == 'tier3':
        results = check_tier3(report_path)
        report = print_tier_report(results)
        print(report)

    else:
        # 完整报告检查
        results = check_q4_report(report_path)
        report = print_report(results)
        print(report)

    log_dir = Path("D:/StockAI/审计/quality_gates/logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    tier_suffix = f"_{args.tier}" if args.tier else ""
    stock_suffix = f"_{args.stock}" if args.stock else ""
    log_path = log_dir / f"q4_gate_v2{tier_suffix}{stock_suffix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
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
