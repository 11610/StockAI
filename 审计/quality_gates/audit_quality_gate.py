"""
审计质量门控 - 检查审计输出本身是否合格
防止审计环节偷工减料
"""
import re
import sys
from pathlib import Path
from datetime import datetime

# === 审计输出最低标准 ===
AUDIT_GATE_CONFIG = {
    'min_lines': 80,           # 审计报告至少80行（不能只有结论）
    'min_evidence_items': 3,   # 至少3条带证据的审计发现
    'require_search_log': True, # 必须有搜索/验证过程记录
    'require_sources': True,    # 必须有引用来源（URL/文档名/页码）
    'require_diff_format': True, # 必须有原文→修正的diff格式
    'require_process': True,    # 必须展示审计过程，不是只有结论
}


def extract_conclusion_sections(text: str) -> list:
    """提取审计发现中的结论段落（用于禁止项定向检测）"""
    sections = []
    # 匹配 "结论：" 或 "**结论**：" 之后到下一个 "来源" 或 "##" 之间的内容
    pattern = r'(?:^|\n)\s*(?:结论|修正建议)[：:]\s*(.+?)(?=\n\s*(?:来源|##|\*\*))'
    for match in re.finditer(pattern, text, re.DOTALL):
        sections.append(match.group(1))
    return sections


def check_fresh_context_claim(text: str) -> bool:
    """检查是否虚假声称Fresh Context审计"""
    # 匹配声称做了Fresh Context审计
    matches = list(re.finditer(r'Fresh Context\s*.*?(审计|反向|独立|审查)', text))
    for match in matches:
        # 获取更宽的上下文（前后100字符）来做排除判断
        context_start = max(0, match.start() - 100)
        context_end = min(len(text), match.end() + 100)
        context = text[context_start:context_end]
        
        # 排除：检查项声明、未声称、N/A、非Fresh Context等
        exclude_patterns = [
            r'如果\s*声称', r'未\s*声称', r'检查项', r'N/A\s*',
            r'未声称', r'非\s*Fresh', r'声明[：:].*?非',
            r'未\s*.*?Fresh Context', r'不是\s*Fresh'
        ]
        excluded = any(re.search(p, context) for p in exclude_patterns)
        if not excluded:
            return True
    return False


def check_vague_conclusions(text: str) -> list:
    """检查审计结论中是否使用模糊用语"""
    issues = []
    conclusions = extract_conclusion_sections(text)
    
    # 模糊审计动词
    vague_verbs = re.compile(r'(?:经核查|经查|经确认)(?!.*过程)')
    for i, conclusion in enumerate(conclusions):
        if vague_verbs.search(conclusion):
            issues.append(f'发现{i+1}结论使用模糊审计动词（经核查/经查/经确认）')
    
    # 模糊程度副词（只在结论段落检测）
    vague_words = re.compile(r'(?:大概|也许|差不多|感觉)(?!\s*性)')
    for i, conclusion in enumerate(conclusions):
        matches = vague_words.findall(conclusion)
        if matches:
            issues.append(f'发现{i+1}结论使用模糊用语（{matches[0]}）')
    
    return issues


def check_audit_report(audit_path: str) -> dict:
    """检查单份审计报告/补丁的质量"""
    text = open(audit_path, 'r', encoding='utf-8').read()
    lines = text.split('\n')
    
    results = {
        'file': Path(audit_path).name,
        'total_lines': len(lines),
        'checks': {},
        'forbidden_found': [],
        'score': 0,
        'max_score': 6,
        'verdict': 'PENDING'
    }
    
    # Check 1: 行数
    results['checks']['line_count'] = len(lines) >= AUDIT_GATE_CONFIG['min_lines']
    
    # Check 2: 搜索/验证过程记录
    has_search_log = bool(re.search(
        r'(搜索|查询|检索|查阅|调研|验证|核对|比对).*?(结果|发现|确认|次|条|项)',
        text, re.DOTALL
    ))
    results['checks']['search_log'] = has_search_log
    
    # Check 3: 引用来源
    has_sources = bool(re.search(
        r'(来源[：:]|出自|引自|见[^，。]{1,20}[页章节]|http|www\.|年报|季报|公告|第\d+页)',
        text
    ))
    results['checks']['sources'] = has_sources
    
    # Check 4: diff格式（原文→修正）
    has_diff = bool(re.search(r'原文[：:]\s*', text)) and \
               bool(re.search(r'(修正[为至]|改为|调整为)[：:]\s*', text))
    results['checks']['diff_format'] = has_diff
    
    # Check 5: 审计过程展示
    has_process = bool(re.search(
        r'(步骤|过程|流程|首先|然后|接着|第一步|第二步|核查步骤)',
        text
    ))
    results['checks']['process'] = has_process
    
    # Check 6: 证据支撑的发现数量
    evidence_pattern = re.compile(
        r'([-\*]\s*.*?发现|修正\d+：|问题\d+：).*?(\d+\.?\d*|\d+%|亿元|万元|PE|PB)',
        re.DOTALL
    )
    evidence_items = len(evidence_pattern.findall(text))
    results['checks']['evidence_count'] = evidence_items >= AUDIT_GATE_CONFIG['min_evidence_items']
    results['evidence_items_found'] = evidence_items
    
    # === 禁止项检查 ===
    
    # 禁止1: 虚假Fresh Context
    if check_fresh_context_claim(text):
        results['forbidden_found'].append('声称Fresh Context审计但未提供会话隔离证据')
    
    # 禁止2: 虚假独立判断
    for match in re.finditer(r'独立判断', text):
        matched_text = match.group(0)
        context = text[max(0, match.start()-20):match.end()+20]
        if not re.search(r'未\s*独立|未提供|检查项', context):
            results['forbidden_found'].append('声称独立判断但未展示独立验证过程')
            break
    
    # 禁止3&4: 模糊用语（只在结论段落检测）
    vague_issues = check_vague_conclusions(text)
    results['forbidden_found'].extend(vague_issues)
    
    # 计算评分
    score = sum([
        results['checks']['line_count'],
        results['checks']['search_log'],
        results['checks']['sources'],
        results['checks']['diff_format'],
        results['checks']['process'],
        results['checks']['evidence_count']
    ])
    results['score'] = score
    
    # 判定
    if score < 3 or results['forbidden_found']:
        results['verdict'] = 'FAIL'
    elif score < 5:
        results['verdict'] = 'WARNING'
    else:
        results['verdict'] = 'PASS'
    
    return results


def print_report(results: dict) -> str:
    """生成ASCII报告（兼容GBK）"""
    lines = []
    lines.append("=" * 60)
    lines.append(f"AUDIT QUALITY GATE: {results['file']}")
    lines.append("=" * 60)
    
    lines.append(f"Total lines: {results['total_lines']} (min: {AUDIT_GATE_CONFIG['min_lines']})")
    lines.append(f"Evidence items: {results['evidence_items_found']} (min: {AUDIT_GATE_CONFIG['min_evidence_items']})")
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
        print("Usage: python audit_quality_gate.py <audit_patch_file>")
        sys.exit(1)
    
    audit_path = sys.argv[1]
    results = check_audit_report(audit_path)
    
    report = print_report(results)
    print(report)
    
    # 同时写入日志
    log_dir = Path("D:/StockAI/审计/quality_gates/logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"audit_gate_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    with open(log_path, 'w', encoding='utf-8') as f:
        f.write(report)
    
    # FAIL时返回非0退出码
    if results['verdict'] == 'FAIL':
        sys.exit(1)
    elif results['verdict'] == 'WARNING':
        sys.exit(2)
    else:
        sys.exit(0)


if __name__ == '__main__':
    main()
