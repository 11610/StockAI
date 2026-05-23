#!/usr/bin/env python3
"""
Q3计算验算脚本 v1.0
自动验算Q3报告中的所有数值计算

用法:
    python tools/q3_calc_verifier.py --report 报告/Q3_京东方A_000725_R3.md
    python tools/q3_calc_verifier.py --auto --date 2026-05-21
"""
from __future__ import annotations
import argparse
import re
import json
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class VerificationResult:
    check_name: str
    q3_value: float
    computed_value: float
    diff_pct: float
    tolerance: float
    passed: bool
    notes: str = ""


def extract_number(text: str, patterns: list[str]) -> Optional[float]:
    """从文本中提取数值"""
    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            try:
                val = m.group(1).replace(',', '')
                return float(val)
            except (ValueError, IndexError):
                continue
    return None


def verify_profit_forecast(text: str) -> list[VerificationResult]:
    """验算利润预测等式"""
    results = []
    
    # 提取驱动项营收
    driver_revenues = []
    for m in re.finditer(r'驱动\d+[\s:：]+[^\n]+[\n\s]+营收\s*[=＝]\s*([\d.]+)', text):
        try:
            driver_revenues.append(float(m.group(1)))
        except ValueError:
            pass
    
    # 提取其他业务营收
    other_revenue = extract_number(text, [
        r'其他业务\s*[=＝]\s*([\d.]+)',
        r'其他\s*[=＝]\s*([\d.]+)',
    ]) or 0
    
    # 提取总营收
    total_revenue_q3 = extract_number(text, [
        r'总营收\s*[=＝]\s*([\d.]+)',
    ])
    
    # 验算：驱动项之和 + 其他 = 总营收
    if total_revenue_q3 is not None:
        computed_total = sum(driver_revenues) + other_revenue
        diff_pct = abs(computed_total - total_revenue_q3) / total_revenue_q3 * 100 if total_revenue_q3 != 0 else 0
        results.append(VerificationResult(
            check_name="利润预测-总营收自洽",
            q3_value=total_revenue_q3,
            computed_value=computed_total,
            diff_pct=diff_pct,
            tolerance=1.0,
            passed=diff_pct <= 1.0,
            notes=f"驱动项: {driver_revenues}, 其他: {other_revenue}"
        ))
    
    # 验算：净利润 = 总营收 × 净利率
    net_profit = extract_number(text, [
        r'净利润\s*[=＝]\s*([\d.]+)',
    ])
    total_revenue = extract_number(text, [
        r'总营收\s*[=＝]\s*([\d.]+)',
    ])
    net_margin = extract_number(text, [
        r'综合净利率\s*[=＝]\s*([\d.]+)',
        r'净利率\s*[=＝]\s*([\d.]+)',
    ])
    
    if net_profit is not None and total_revenue is not None and net_margin is not None:
        margin_frac = net_margin / 100
        computed_np = total_revenue * margin_frac
        diff_pct = abs(computed_np - net_profit) / net_profit * 100 if net_profit != 0 else 0
        results.append(VerificationResult(
            check_name="利润预测-净利润计算",
            q3_value=net_profit,
            computed_value=computed_np,
            diff_pct=diff_pct,
            tolerance=1.0,
            passed=diff_pct <= 1.0,
        ))
    
    # 验算：归母净利润 = 净利润 × (1-少数股东比例)
    parent_profit = extract_number(text, [
        r'归母净利润\s*[=＝]\s*([\d.]+)',
    ])
    minority_ratio = extract_number(text, [
        r'少数股东[损益]*比例\s*([\d.]+)',
        r'少数股东\s*([\d.]+)',
    ])
    
    if parent_profit is not None and net_profit is not None and minority_ratio is not None:
        minority_frac = minority_ratio / 100
        computed_pp = net_profit * (1 - minority_frac)
        diff_pct = abs(computed_pp - parent_profit) / parent_profit * 100 if parent_profit != 0 else 0
        results.append(VerificationResult(
            check_name="利润预测-归母净利润计算",
            q3_value=parent_profit,
            computed_value=computed_pp,
            diff_pct=diff_pct,
            tolerance=1.0,
            passed=diff_pct <= 1.0,
        ))
    
    return results


def verify_valuation(text: str) -> list[VerificationResult]:
    """验算估值等式"""
    results = []
    
    # 提取关键参数
    forecast_profit = extract_number(text, [
        r'预测净利润\w*\s*([\d.]+)',
        r'归母净利润\s*[=＝]\s*([\d.]+)',
    ])
    pe = extract_number(text, [
        r'合理PE\s*[=＝]\s*([\d.]+)',
        r'PE\s*[=＝]\s*([\d.]+)',
    ])
    total_shares = extract_number(text, [
        r'总股本\s*[=＝]\s*([\d.]+)',
    ])
    target_price = extract_number(text, [
        r'目标价\s*[=＝]\s*([\d.]+)',
        r'基础目标价\s*[=＝]\s*([\d.]+)',
    ])
    
    # 验算：目标价 = 净利润 × PE / 总股本
    if all(v is not None for v in [forecast_profit, pe, total_shares, target_price]):
        computed_tp = forecast_profit * pe / total_shares
        diff_pct = abs(computed_tp - target_price) / target_price * 100 if target_price != 0 else 0
        results.append(VerificationResult(
            check_name="估值-目标价计算",
            q3_value=target_price,
            computed_value=computed_tp,
            diff_pct=diff_pct,
            tolerance=5.0,
            passed=diff_pct <= 5.0,
        ))
    
    # 验算治理折价
    gov_discount = extract_number(text, [
        r'治理折价率\s*[:＝]?\s*([\d.]+)',
    ])
    gov_discounted_price = extract_number(text, [
        r'治理折价后\w*\s*[=＝]\s*([\d.]+)',
    ])
    
    if all(v is not None for v in [target_price, gov_discount, gov_discounted_price]):
        discount_frac = gov_discount / 100
        computed_gdp = target_price * (1 - discount_frac)
        diff_pct = abs(computed_gdp - gov_discounted_price) / gov_discounted_price * 100 if gov_discounted_price != 0 else 0
        results.append(VerificationResult(
            check_name="估值-治理折价计算",
            q3_value=gov_discounted_price,
            computed_value=computed_gdp,
            diff_pct=diff_pct,
            tolerance=1.0,
            passed=diff_pct <= 1.0,
        ))
    
    # 验算宏观调整
    macro_adj = extract_number(text, [
        r'宏观风险调整因子\s*[:＝]?\s*([+-]?[\d.]+)',
        r'宏观调整因子\s*[:＝]?\s*([+-]?[\d.]+)',
    ])
    macro_adjusted_price = extract_number(text, [
        r'宏观调整后\w*\s*[=＝]\s*([\d.]+)',
    ])
    base_for_macro = gov_discounted_price or target_price
    
    if all(v is not None for v in [base_for_macro, macro_adj, macro_adjusted_price]):
        adj_frac = macro_adj / 100
        computed_map = base_for_macro * (1 + adj_frac)
        diff_pct = abs(computed_map - macro_adjusted_price) / macro_adjusted_price * 100 if macro_adjusted_price != 0 else 0
        results.append(VerificationResult(
            check_name="估值-宏观调整计算",
            q3_value=macro_adjusted_price,
            computed_value=computed_map,
            diff_pct=diff_pct,
            tolerance=1.0,
            passed=diff_pct <= 1.0,
        ))
    
    return results


def verify_trading_elements(text: str) -> list[VerificationResult]:
    """验算交易价格体系"""
    results = []
    
    # 提取参数
    current_price = extract_number(text, [
        r'当前价\s*[:＝]?\s*([\d.]+)',
    ])
    buy_price = extract_number(text, [
        r'保守买入价\s*[:＝]?\s*([\d.]+)',
        r'买入价\s*[:＝]?\s*([\d.]+)',
    ])
    stop_loss = extract_number(text, [
        r'硬性止损价\s*[:＝]?\s*([\d.]+)',
        r'止损价\s*[:＝]?\s*([\d.]+)',
    ])
    target = extract_number(text, [
        r'目标价\s*[:＝]?\s*([\d.]+)',
        r'T1目标价\s*[:＝]?\s*([\d.]+)',
    ])
    upside = extract_number(text, [
        r'Upside\s*[:＝]?\s*([\d.]+)',
    ])
    downside = extract_number(text, [
        r'Downside\s*[:＝]?\s*([\d.]+)',
    ])
    odds = extract_number(text, [
        r'赔率\s*[:＝]?\s*([\d.]+)',
    ])
    
    # 验算：止损价 = 买入价 × 0.93
    if buy_price is not None and stop_loss is not None:
        computed_sl = buy_price * 0.93
        diff_pct = abs(computed_sl - stop_loss) / stop_loss * 100 if stop_loss != 0 else 0
        results.append(VerificationResult(
            check_name="交易-止损价计算",
            q3_value=stop_loss,
            computed_value=computed_sl,
            diff_pct=diff_pct,
            tolerance=1.0,
            passed=diff_pct <= 1.0,
        ))
    
    # 验算：Upside = (目标价-当前价)/当前价
    if all(v is not None for v in [current_price, target, upside]):
        computed_up = (target - current_price) / current_price * 100 if current_price != 0 else 0
        diff_pct = abs(computed_up - upside) / abs(upside) * 100 if upside != 0 else 0
        results.append(VerificationResult(
            check_name="交易-Upside计算",
            q3_value=upside,
            computed_value=computed_up,
            diff_pct=diff_pct,
            tolerance=2.0,
            passed=diff_pct <= 2.0,
        ))
    
    # 验算：Downside = (当前价-止损价)/当前价
    if all(v is not None for v in [current_price, stop_loss, downside]):
        computed_down = (current_price - stop_loss) / current_price * 100 if current_price != 0 else 0
        diff_pct = abs(computed_down - downside) / abs(downside) * 100 if downside != 0 else 0
        results.append(VerificationResult(
            check_name="交易-Downside计算",
            q3_value=downside,
            computed_value=computed_down,
            diff_pct=diff_pct,
            tolerance=2.0,
            passed=diff_pct <= 2.0,
        ))
    
    # 验算：赔率 = Upside/Downside
    if all(v is not None for v in [upside, downside, odds]):
        computed_odds = upside / downside if downside != 0 else 0
        diff_pct = abs(computed_odds - odds) / odds * 100 if odds != 0 else 0
        results.append(VerificationResult(
            check_name="交易-赔率计算",
            q3_value=odds,
            computed_value=computed_odds,
            diff_pct=diff_pct,
            tolerance=2.0,
            passed=diff_pct <= 2.0,
        ))
    
    return results


def verify_sensitivity_matrix(text: str) -> list[VerificationResult]:
    """验算敏感性分析矩阵"""
    results = []
    
    # 尝试提取3x3矩阵
    matrix_rows = re.findall(
        r'\|\s*[^|]+\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|',
        text
    )
    
    if len(matrix_rows) >= 3:
        # 基础验算：检查行列逻辑关系
        # 如果矩阵完整，验证基准值是否与R1一致
        base_target = extract_number(text, [r'目标价\s*[:＝]?\s*([\d.]+)'])
        if base_target is not None:
            # 中间行中间列应该是基准值
            mid_mid = float(matrix_rows[1][1]) if len(matrix_rows[1]) > 1 else None
            if mid_mid is not None:
                diff_pct = abs(mid_mid - base_target) / base_target * 100 if base_target != 0 else 0
                results.append(VerificationResult(
                    check_name="敏感性-基准值一致性",
                    q3_value=base_target,
                    computed_value=mid_mid,
                    diff_pct=diff_pct,
                    tolerance=5.0,
                    passed=diff_pct <= 5.0,
                    notes="矩阵中心值应与目标价一致"
                ))
    
    return results


def verify_report(report_path: Path) -> dict:
    """验算完整报告"""
    with open(report_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    all_results = []
    all_results.extend(verify_profit_forecast(text))
    all_results.extend(verify_valuation(text))
    all_results.extend(verify_trading_elements(text))
    all_results.extend(verify_sensitivity_matrix(text))
    
    passed = sum(1 for r in all_results if r.passed)
    failed = sum(1 for r in all_results if not r.passed)
    
    return {
        'report': str(report_path),
        'total_checks': len(all_results),
        'passed': passed,
        'failed': failed,
        'pass_rate': passed / len(all_results) * 100 if all_results else 0,
        'results': [asdict(r) for r in all_results],
    }


def main():
    parser = argparse.ArgumentParser(description='Q3计算验算脚本')
    parser.add_argument('--report', type=Path, help='Q3报告路径')
    parser.add_argument('--auto', action='store_true', help='自动模式：查找最新Q3报告')
    parser.add_argument('--date', default='2026-05-21', help='日期')
    parser.add_argument('--output', type=Path, help='输出JSON路径')
    
    args = parser.parse_args()
    
    if args.auto:
        report_dir = Path('D:/StockAI/报告') / args.date
        if not report_dir.exists():
            print(f'报告目录不存在: {report_dir}')
            return
        # 查找Q3报告
        q3_reports = list(report_dir.glob('*个股深度筛选*'))
        if not q3_reports:
            print('未找到Q3报告')
            return
        report_path = q3_reports[0]
    elif args.report:
        report_path = args.report
    else:
        parser.print_help()
        return
    
    result = verify_report(report_path)
    
    # 输出结果
    output_path = args.output or Path(f'多轮复核工作流/rounds_q3q4/q3_{args.date}_验算报告.json')
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    print(f'验算完成: {result["passed"]}/{result["total_checks"]} 通过 ({result["pass_rate"]:.1f}%)')
    if result['failed'] > 0:
        print(f'发现 {result["failed"]} 项未通过:')
        for r in result['results']:
            if not r['passed']:
                print(f'  [FAIL] {r["check_name"]}: Q3={r["q3_value"]:.4f}, 验算={r["computed_value"]:.4f}, 差异={r["diff_pct"]:.2f}%')
    else:
        print('  [PASS] 所有检查通过')


if __name__ == '__main__':
    main()
