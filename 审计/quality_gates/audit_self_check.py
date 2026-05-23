"""
审计补丁偷工减料自检脚本
检查已生成的审计补丁是否包含搜索痕迹、引用来源、审计过程
输出到文件以规避GBK编码问题
"""
import glob
import os
import re
from datetime import datetime

def check_audit_patch(patch_path: str) -> dict:
    text = open(patch_path, 'r', encoding='utf-8').read()
    lines = text.split('\n')
    
    checks = {}
    
    # 1. 搜索痕迹检查
    checks['has_search_log'] = bool(re.search(r'搜索|查询|检索|查阅|调研', text)) and \
                               bool(re.search(r'次|条|项|个结果', text))
    
    # 2. 引用来源检查
    checks['has_source'] = bool(re.search(r'http|年报第|来源[：:]|出自|引自|见[^，。]+页', text))
    
    # 3. 审计过程展示
    checks['has_process'] = bool(re.search(r'我发现|核查发现|复现|验证|比对|交叉', text))
    
    # 4. 具体diff
    checks['has_diff'] = bool(re.search(r'原文[：:]|修正[为至][：:]|改为[：:]', text))
    
    # 5. 行数
    checks['line_count'] = len(lines)
    
    # 6. 证据链（关键：审计发现必须有证据支撑，不能只有结论）
    checks['has_evidence'] = bool(re.search(r'数据|表格|计算|验证|来源', text)) and len(text) > 1000
    
    # 7. Fresh Context真实性（如果声称Fresh Context，必须有独立上下文证据）
    checks['claims_fresh'] = 'Fresh' in text or 'fresh' in text or '独立' in text
    
    # 8. 禁止项检查（审计补丁本身不应有这些）
    checks['has_vague'] = bool(re.search(r'大概|可能|也许|差不多|感觉|我认为[^，。]{0,5}', text))
    
    return checks

def main():
    report = []
    report.append("=" * 60)
    report.append("AUDIT PATCH SELF-CHECK REPORT")
    report.append(f"Generated: {datetime.now().isoformat()}")
    report.append("=" * 60)
    report.append("")
    
    patch_dir = "D:/StockAI/审计/patches_20260521"
    
    for f in sorted(glob.glob(f"{patch_dir}/*.md")):
        name = os.path.basename(f)
        checks = check_audit_patch(f)
        
        report.append(f"FILE: {name}")
        report.append(f"  Lines: {checks['line_count']}")
        report.append(f"  Search log:     {'[OK]' if checks['has_search_log'] else '[FAIL]'}")
        report.append(f"  Source cited:   {'[OK]' if checks['has_source'] else '[FAIL]'}")
        report.append(f"  Process shown:  {'[OK]' if checks['has_process'] else '[FAIL]'}")
        report.append(f"  Diff provided:  {'[OK]' if checks['has_diff'] else '[FAIL]'}")
        report.append(f"  Evidence chain: {'[OK]' if checks['has_evidence'] else '[FAIL]'}")
        report.append(f"  Vague language: {'[FAIL]' if checks['has_vague'] else '[OK]'}")
        
        # 综合评分
        score = sum([
            checks['has_search_log'],
            checks['has_source'],
            checks['has_process'],
            checks['has_diff'],
            checks['has_evidence'],
            not checks['has_vague']
        ])
        
        if score < 3:
            report.append(f"  VERDICT: FAIL ({score}/6) - Suspected shortcut")
        elif score < 5:
            report.append(f"  VERDICT: WARNING ({score}/6) - Thin audit")
        else:
            report.append(f"  VERDICT: PASS ({score}/6)")
        report.append("")
    
    report.append("=" * 60)
    report.append("KEY FINDINGS")
    report.append("=" * 60)
    report.append("")
    report.append("Issue 1: No search logs in any audit patch")
    report.append("  -> Patches claim 'Round X found' but show no search trace")
    report.append("  -> Cannot verify if audit actually performed the claimed checks")
    report.append("")
    report.append("Issue 2: No source citations (URLs, page numbers, document names)")
    report.append("  -> Claims like '2024 annual report shows 65.2%' are unverifiable")
    report.append("  -> Fresh Context audit claims are fabricated (same context)")
    report.append("")
    report.append("Issue 3: Audit process not shown, only conclusions")
    report.append("  -> Good audit should show: what was checked -> how -> what found")
    report.append("  -> Current patches jump directly to conclusions")
    report.append("")
    report.append("Issue 4: Q4 patch claims Fresh Context but was done in same session")
    report.append("  -> False claim of independent review")
    report.append("")
    report.append("RECOMMENDATION: All 4 audit patches need redo with proper evidence")
    
    output_path = "D:/StockAI/审计/quality_gates/audit_self_check_report.txt"
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(report))
    
    print(f"Report written to: {output_path}")
    return output_path

if __name__ == '__main__':
    main()
