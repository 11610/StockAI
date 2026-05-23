"""
Q5 回测验证报告质量门控 V2.2
v2.2变更：
- 移除计数型阈值（总行数>=250、修正建议>=1等）
- 保留过程质量检查：历史修正追踪、系统性偏差、修正建议完整性
- 新增执行纪律检查
- max_score: 14
"""
import re
import sys
from pathlib import Path
from datetime import datetime

Q5_CONFIG = {
    'max_score': 14,
}


def check_discipline(text: str) -> dict:
    """检查执行纪律（v2.2新增）"""
    score = 0
    max_score = 4
    results = []

    has_web_search = '联网搜索' in text or 'web_search' in text or '搜索' in text
    results.append({
        'item': '联网搜索',
        'found': has_web_search,
        'score': 1 if has_web_search else 0,
    })
    score += 1 if has_web_search else 0

    has_parallel = '并行' in text or 'parallel' in text or '多Agent' in text
    results.append({
        'item': '并行Agent/多Agent',
        'found': has_parallel,
        'score': 1 if has_parallel else 0,
    })
    score += 1 if has_parallel else 0

    has_sequential = 'sequentialthinking' in text or '分步思考' in text or '逐步推理' in text
    results.append({
        'item': 'sequentialthinking/分步推理',
        'found': has_sequential,
        'score': 1 if has_sequential else 0,
    })
    score += 1 if has_sequential else 0

    has_audit_complete = '<audit_complete>' in text or '审计完成' in text
    results.append({
        'item': '<audit_complete>/审计完成标记',
        'found': has_audit_complete,
        'score': 1 if has_audit_complete else 0,
    })
    score += 1 if has_audit_complete else 0

    return {
        'name': '执行纪律',
        'score': score,
        'max_score': max_score,
        'passed': score >= 3,
        'details': results,
    }


def check_tier1_q1q4_summary(text: str) -> dict:
    """Tier 1: Q1-Q4结果摘要"""
    score = 0
    max_score = 2
    results = []

    has_q1q4 = all(f'Q{i}' in text for i in range(1, 5))
    results.append({
        'item': 'Q1-Q4全部提及',
        'found': has_q1q4,
        'score': 1 if has_q1q4 else 0,
    })
    score += 1 if has_q1q4 else 0

    has_ab_track = 'A轨' in text and 'B轨' in text
    results.append({
        'item': 'A轨/B轨候选池提及',
        'found': has_ab_track,
        'score': 1 if has_ab_track else 0,
    })
    score += 1 if has_ab_track else 0

    return {
        'name': 'Tier 1: Q1-Q4结果摘要',
        'score': score,
        'max_score': max_score,
        'passed': score >= 1,
        'details': results,
    }


def check_tier2_historical_tracking(text: str) -> dict:
    """Tier 2: 历史修正追踪"""
    score = 0
    max_score = 2
    results = []

    has_tracking_table = '修正追踪' in text or '历史修正' in text
    results.append({
        'item': '历史修正追踪表存在',
        'found': has_tracking_table,
        'score': 1 if has_tracking_table else 0,
    })
    score += 1 if has_tracking_table else 0

    has_urgency = 'urgency' in text.lower() or '延期' in text
    results.append({
        'item': '延期/urgency升级判断存在',
        'found': has_urgency,
        'score': 1 if has_urgency else 0,
    })
    score += 1 if has_urgency else 0

    return {
        'name': 'Tier 2: 历史修正追踪',
        'score': score,
        'max_score': max_score,
        'passed': score >= 1,
        'details': results,
    }


def check_tier3_systematic_bias(text: str) -> dict:
    """Tier 3: 系统性偏差"""
    score = 0
    max_score = 2
    results = []

    has_bias_desc = '偏差' in text and ('预测' in text or '实际' in text)
    results.append({
        'item': '偏差现象描述存在',
        'found': has_bias_desc,
        'score': 1 if has_bias_desc else 0,
    })
    score += 1 if has_bias_desc else 0

    has_root_cause = '根因' in text or '根因分析' in text
    results.append({
        'item': '根因分析存在',
        'found': has_root_cause,
        'score': 1 if has_root_cause else 0,
    })
    score += 1 if has_root_cause else 0

    return {
        'name': 'Tier 3: 系统性偏差',
        'score': score,
        'max_score': max_score,
        'passed': score >= 1,
        'details': results,
    }


def check_tier4_adjustments(text: str) -> dict:
    """Tier 4: 修正优化"""
    score = 0
    max_score = 2
    results = []

    has_adjustment_table = '修正建议' in text or '修正' in text
    results.append({
        'item': '修正建议表存在',
        'found': has_adjustment_table,
        'score': 1 if has_adjustment_table else 0,
    })
    score += 1 if has_adjustment_table else 0

    has_falsification = '证伪' in text or 'falsification' in text.lower()
    results.append({
        'item': '最小证伪条件存在',
        'found': has_falsification,
        'score': 1 if has_falsification else 0,
    })
    score += 1 if has_falsification else 0

    return {
        'name': 'Tier 4: 修正优化',
        'score': score,
        'max_score': max_score,
        'passed': score >= 1,
        'details': results,
    }


def check_tier5_qualified_judgment(text: str) -> dict:
    """Tier 5: 合格判断"""
    score = 0
    max_score = 2
    results = []

    has_module_eval = '合格' in text and '模块' in text
    results.append({
        'item': '模块评估/合格判断存在',
        'found': has_module_eval,
        'score': 1 if has_module_eval else 0,
    })
    score += 1 if has_module_eval else 0

    has_key_judgment = '关键判断' in text
    results.append({
        'item': '关键判断存在',
        'found': has_key_judgment,
        'score': 1 if has_key_judgment else 0,
    })
    score += 1 if has_key_judgment else 0

    return {
        'name': 'Tier 5: 合格判断',
        'score': score,
        'max_score': max_score,
        'passed': score >= 1,
        'details': results,
    }


def check_tier8_pending_confirmation(text: str) -> dict:
    """Tier 8: 待用户确认事项"""
    score = 0
    max_score = 2
    results = []

    has_pending = '待确认' in text or '待用户' in text
    results.append({
        'item': '待确认事项表存在',
        'found': has_pending,
        'score': 1 if has_pending else 0,
    })
    score += 1 if has_pending else 0

    has_confirm_method = '确认方式' in text
    results.append({
        'item': '确认方式说明存在',
        'found': has_confirm_method,
        'score': 1 if has_confirm_method else 0,
    })
    score += 1 if has_confirm_method else 0

    return {
        'name': 'Tier 8: 待用户确认事项',
        'score': score,
        'max_score': max_score,
        'passed': score >= 1,
        'details': results,
    }


def run_gate(report_path: Path) -> dict:
    """运行Q5门控"""
    text = report_path.read_text(encoding='utf-8')

    results = []
    results.append(check_discipline(text))
    results.append(check_tier1_q1q4_summary(text))
    results.append(check_tier2_historical_tracking(text))
    results.append(check_tier3_systematic_bias(text))
    results.append(check_tier4_adjustments(text))
    results.append(check_tier5_qualified_judgment(text))
    results.append(check_tier8_pending_confirmation(text))

    total_score = sum(r['score'] for r in results)
    max_score = sum(r['max_score'] for r in results)
    all_passed = all(r['passed'] for r in results)

    return {
        'stage': 'Q5',
        'version': '2.2',
        'passed': all_passed,
        'score': total_score,
        'max_score': max_score,
        'score_pct': round(total_score / max_score * 100, 1) if max_score > 0 else 0,
        'results': results,
        'timestamp': datetime.now().isoformat(),
    }


def main():
    if len(sys.argv) < 2:
        print("用法: python q5_backtest_gate_v2.py <报告文件路径>")
        sys.exit(1)

    report_path = Path(sys.argv[1])
    if not report_path.exists():
        print(f"[FAIL] 报告文件不存在: {report_path}")
        sys.exit(1)

    result = run_gate(report_path)

    print(f"\n{'='*60}")
    print(f"Q5 回测验证报告质量门控 V2.2")
    print(f"{'='*60}")
    print(f"报告: {report_path.name}")
    print(f"得分: {result['score']}/{result['max_score']} ({result['score_pct']}%)")
    print(f"结果: {'PASS' if result['passed'] else 'FAIL'}")
    print(f"{'='*60}")

    for r in result['results']:
        status = "PASS" if r['passed'] else "FAIL"
        print(f"\n[{status}] {r['name']}: {r['score']}/{r['max_score']}")
        for d in r.get('details', []):
            icon = "[OK]" if d['found'] else "[FAIL]"
            print(f"  {icon} {d['item']}")

    print(f"\n{'='*60}")
    if result['passed']:
        print("[OK] Q5门控通过")
    else:
        print("[FAIL] Q5门控未通过，请根据失败项修正")
    print(f"{'='*60}")

    sys.exit(0 if result['passed'] else 1)


if __name__ == '__main__':
    main()
