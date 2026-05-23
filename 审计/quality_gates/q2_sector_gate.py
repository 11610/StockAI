"""
Q2板块分析质量门控 V3.0
支持：完整报告检查 + 分章节检查（增量生成用）
修改：移除计数型数据检查，新增执行纪律检查，简化评分逻辑
"""
import re
import sys
import argparse
from pathlib import Path
from datetime import datetime

# === Q2配置 ===
Q2_CONFIG = {
    'required_sections': [
        '宏观背景定位',
        '市场全景扫描',
        '五维评分详表',
        '候选板块深度分析',
        '排除板块简析',
        '候选排序与策略建议',
        '数据合规声明',
        '总结',
    ],
}

# === 章节检查标准（仅保留存在性与禁止项） ===
CHAPTER_STANDARDS = {
    'ch1': {
        'name': '一、宏观背景定位',
        'forbidden': [r'不引用Q1', r'未说明影响'],
    },
    'ch2': {
        'name': '二、市场全景扫描',
        'forbidden': [r'市场情绪一般', r'市场情绪尚可', r'市场情绪平稳'],
    },
    'ch3': {
        'name': '三、五维评分详表',
        'forbidden': [r'只评\s*\d+\s*个板块'],
    },
    'ch4_data': {
        'name': '数据快照',
        'forbidden': [],
    },
    'ch4_five': {
        'name': '五维评分拆解',
        'forbidden': [],
    },
    'ch4_theory': {
        'name': '五套理论融合走势判断',
        'forbidden': [r'只写.*就结束'],
    },
    'ch4_sustain': {
        'name': '持续性评估',
        'forbidden': [],
    },
    'ch4_supply': {
        'name': '供应链瓶颈猎手方法论',
        'forbidden': [],
    },
    'ch5': {
        'name': '五、排除板块简析',
        'forbidden': [],
    },
    'ch6': {
        'name': '六、候选排序与策略建议',
        'forbidden': [r'建议关注', r'建议重点关注'],
    },
    'ch7': {
        'name': '七、数据合规声明',
        'forbidden': [],
    },
    'ch8': {
        'name': '八、总结',
        'forbidden': [],
    },
}

Q2_FORBIDDEN = [
    (r'市场情绪一般|市场情绪尚可|市场情绪平稳', '市场情绪描述过于模糊，必须有具体数字'),
    (r'板块表现分化|板块轮动加快|结构性行情', '没有具体板块分析就下结论'),
    (r'建议关注|建议重点关注', '没有给出具体评分和排序就给出建议'),
]

# === 执行纪律检查配置 ===
DISCIPLINE_CHECKS = {
    'web_search': r"(search_queries|联网搜索|SearchWeb|FetchURL|L2\s*[搜索核实])\s*[：:=]\s*\d+|搜索\s*\d+\s*次",
    'multi_round': r"(sequentialthinking|深度思考|多轮复核|R[0-9]+轮|第[一二三四五]轮)",
    'incremental': r"(Step\s*\d+|Tier\s*\d+|分段生成|增量输出|章节\s*\d+)",
    'reverse_audit': r"(红队|反向审核|反向审计|Fresh\s*Context|独立终审|audit_complete)",
}


def extract_chapter(text: str, chapter_name: str) -> str:
    """提取指定章节的文本"""
    # 按 '\n## ' 分割（一级标题），找到包含章节名的 chunk
    chunks = text.split('\n## ')
    for chunk in chunks:
        first_line = chunk.split('\n')[0].strip()
        # 匹配 "一、章节名" 或 "章节名"
        if chapter_name in first_line or first_line.endswith(chapter_name):
            return '## ' + chunk
    # 如果没找到，尝试在 "候选板块深度分析" 范围内查找子章节
    if chapter_name in ['数据快照', '五维评分拆解', '五套理论融合走势判断',
                         '持续性评估', '供应链瓶颈猎手方法论']:
        ch4_start = text.find('## 四、候选板块深度分析')
        ch4_end = text.find('## 五、')
        if ch4_start >= 0:
            ch4_text = text[ch4_start:ch4_end if ch4_end > 0 else len(text)]
            # 在ch4范围内查找子章节
            for chunk in ch4_text.split('\n#### '):
                first_line = chunk.split('\n')[0].strip()
                if chapter_name in first_line:
                    return '#### ' + chunk
            for chunk in ch4_text.split('\n### '):
                first_line = chunk.split('\n')[0].strip()
                if chapter_name in first_line:
                    return '### ' + chunk
    return ''


def check_discipline(text: str) -> dict:
    """检查执行纪律（联网/复核/分部/反向审核）"""
    discipline_names = {
        'web_search': '联网查询',
        'multi_round': '多轮复核/深度思考',
        'incremental': '分部输出',
        'reverse_audit': '反向审核/红队',
    }
    result = {}
    for key, pattern in DISCIPLINE_CHECKS.items():
        found = bool(re.search(pattern, text, re.IGNORECASE))
        result[discipline_names[key]] = found
    return result


def check_chapter(text: str, chapter_key: str) -> dict:
    """检查单个章节（仅存在性与禁止项）"""
    std = CHAPTER_STANDARDS[chapter_key]
    chapter_name = std['name'].split('、')[-1] if '、' in std['name'] else std['name']
    chapter_text = extract_chapter(text, chapter_name)

    # 如果没找到，可能是独立章节文件（不是完整报告）
    if not chapter_text:
        # 子章节在"候选板块深度分析"范围内查找
        if chapter_name in ['数据快照', '五维评分拆解', '五套理论融合走势判断',
                             '持续性评估', '供应链瓶颈猎手方法论']:
            ch4 = extract_chapter(text, '候选板块深度分析')
            if ch4:
                chapter_text = ch4
            elif chapter_name in text:
                chapter_text = text
        else:
            if chapter_name in text:
                chapter_text = text

    # 禁止项检查
    forbidden = []
    for pat, desc in Q2_FORBIDDEN:
        if re.search(pat, chapter_text):
            forbidden.append(desc)
    for pat in std.get('forbidden', []):
        if pat and re.search(pat, chapter_text):
            forbidden.append(f"章节特定禁止项: {pat}")

    passed = bool(chapter_text) and not forbidden

    return {
        'name': std['name'],
        'forbidden': forbidden,
        'passed': passed,
        'text_found': bool(chapter_text),
    }


def check_full_report(report_path: str) -> dict:
    """检查完整Q2报告（简化逻辑）"""
    text = open(report_path, 'r', encoding='utf-8').read()

    results = {
        'file': Path(report_path).name,
        'checks': {},
        'forbidden_found': [],
        'discipline': {},
        'verdict': 'PENDING'
    }

    # Check 1: 强制章节
    missing_sections = []
    for section in Q2_CONFIG['required_sections']:
        if section not in text:
            missing_sections.append(section)
    results['checks']['required_sections'] = len(missing_sections) == 0
    results['missing_sections'] = missing_sections

    # Check 2: 数据合规声明
    results['checks']['compliance'] = '数据合规' in text or '数据来源' in text

    # Check 3: 禁止项（全局）
    for pattern, desc in Q2_FORBIDDEN:
        if re.search(pattern, text):
            results['forbidden_found'].append(desc)

    # Check 4: 执行纪律
    results['discipline'] = check_discipline(text)

    # 简化判定: FAIL = 强制章节缺失 或 禁止项触发 或 执行纪律缺失 或 合规声明缺失
    has_fail = (
        not results['checks']['required_sections']
        or not results['checks']['compliance']
        or bool(results['forbidden_found'])
        or not all(results['discipline'].values())
    )

    results['verdict'] = 'PASS' if not has_fail else 'FAIL'

    return results


def print_full_report(results: dict) -> str:
    lines = []
    lines.append("=" * 60)
    lines.append(f"Q2 SECTOR ANALYSIS GATE: {results['file']}")
    lines.append("=" * 60)

    if results.get('missing_sections'):
        lines.append("MISSING SECTIONS:")
        for s in results['missing_sections']:
            lines.append(f"  [FAIL] {s}")
        lines.append("")

    lines.append("CHECKS:")
    for check, passed in results['checks'].items():
        icon = '[PASS]' if passed else '[FAIL]'
        lines.append(f"  {icon} {check}")

    lines.append("")
    lines.append("DISCIPLINE:")
    for name, found in results['discipline'].items():
        icon = '[PASS]' if found else '[FAIL]'
        lines.append(f"  {icon} {name}")

    if results['forbidden_found']:
        lines.append("")
        lines.append("FORBIDDEN ITEMS FOUND:")
        for item in results['forbidden_found']:
            lines.append(f"  [BAN] {item}")

    lines.append("")
    lines.append(f"VERDICT: {results['verdict']}")
    lines.append("=" * 60)

    return '\n'.join(lines)


def print_chapter_report(chapter_key: str, result: dict) -> str:
    lines = []
    lines.append("=" * 60)
    lines.append(f"Q2 CHAPTER GATE: {result['name']}")
    lines.append("=" * 60)

    if not result['text_found']:
        lines.append("[FAIL] 章节文本未找到")
    else:
        lines.append("[PASS] 章节文本已找到")

    if result['forbidden']:
        lines.append("")
        lines.append("FORBIDDEN:")
        for item in result['forbidden']:
            lines.append(f"  [BAN] {item}")

    lines.append("")
    if result['passed']:
        lines.append("[PASS] 章节检查通过")
    else:
        lines.append("[FAIL] 章节检查未通过，需要重写")
    lines.append("=" * 60)

    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description="Q2板块分析质量门控")
    parser.add_argument("report", help="报告文件路径")
    parser.add_argument("--chapter", choices=list(CHAPTER_STANDARDS.keys()),
                        help="检查单个章节（增量生成用）")
    args = parser.parse_args()

    if args.chapter:
        # 分章节检查
        text = open(args.report, 'r', encoding='utf-8').read()
        result = check_chapter(text, args.chapter)
        report = print_chapter_report(args.chapter, result)
        print(report)

        log_dir = Path("D:/StockAI/审计/quality_gates/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"q2_gate_chapter_{args.chapter}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write(report)

        sys.exit(0 if result['passed'] else 1)
    else:
        # 完整报告检查
        results = check_full_report(args.report)
        report = print_full_report(results)
        print(report)

        log_dir = Path("D:/StockAI/审计/quality_gates/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"q2_gate_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write(report)

        sys.exit(0 if results['verdict'] == 'PASS' else 1)


if __name__ == '__main__':
    main()
