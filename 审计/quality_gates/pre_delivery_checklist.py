"""
交付前强制自检脚本
每次产出报告后必须运行此脚本，任何FAIL = 禁止交付
"""
from __future__ import annotations
import sys
import subprocess
import re
import traceback
import json
from pathlib import Path
from typing import Optional
from datetime import datetime

PROJECT_ROOT = Path('D:/StockAI')

# === 每日必须产出的报告清单 ===
REQUIRED_REPORTS = {
    'Q1_宏观方向': {
        'pattern': '指数方向预测_*_五维融合深度分析.md',
        'gate': 'quality_gate.py',
        'gate_args': ['--q-stage', 'Q1', '--report'],
        'path': '报告/{date}/',
        'product': 'Q1_product.json',
        'schema': 'data/products/schema/Q1_product_schema.json',
    },
    'Q2_板块分析': {
        'pattern': '板块分析_*_五维评分.md',
        'gate': 'q2_sector_gate.py',
        'path': '报告/{date}/',
        'product': 'Q2_product.json',
        'schema': 'data/products/schema/Q2_product_schema.json',
    },
    'Q3_个股筛选': {
        'pattern': '个股深度筛选与推荐_*.md',
        'gate': 'q3_stock_gate_v2.py',
        'path': '报告/{date}/',
        'product': 'Q3_product.json',
        'schema': 'data/products/schema/Q3_product_schema.json',
    },
    'Q4_风险审核': {
        'pattern': '个股风险审核报告_*.md',
        'gate': 'q4_review_gate_v2.py',
        'path': '报告/{date}/',
        'product': 'Q4_product.json',
        'schema': 'data/products/schema/Q4_product_schema.json',
    },
}

GATE_DIR = Path('D:/StockAI/审计/quality_gates')
REPORT_DIR = Path('D:/StockAI/报告')


def find_report(date_str: str, pattern: str) -> Optional[Path]:
    """查找指定日期的报告文件"""
    date_dir = REPORT_DIR / date_str
    if not date_dir.exists():
        return None
    matches = list(date_dir.glob(pattern.replace('{date}', '*')))
    return matches[0] if matches else None


def run_gate(gate_script: str, report_path: Path, gate_args: list = None) -> dict:
    """运行门控脚本"""
    gate_path = GATE_DIR / gate_script
    if not gate_path.exists():
        return {'ok': False, 'error': f'门控脚本不存在: {gate_script}'}
    
    cmd = [sys.executable, str(gate_path)]
    if gate_args:
        cmd.extend(gate_args)
    cmd.append(str(report_path))
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True, timeout=30,
            encoding='utf-8', errors='replace'
        )
        ok = result.returncode == 0
        output = result.stdout
        # 提取SCORE行
        score_line = [l for l in output.split('\n') if 'SCORE:' in l]
        score = score_line[0] if score_line else 'N/A'
        # 提取VERDICT行
        verdict_line = [l for l in output.split('\n') if 'VERDICT:' in l]
        verdict = verdict_line[0] if verdict_line else 'N/A'
        return {'ok': ok, 'score': score, 'verdict': verdict, 'output': output}
    except Exception as e:
        return {'ok': False, 'error': str(e)}


def check_lines(report_path: Path, min_lines: int) -> bool:
    """检查行数"""
    with open(report_path, 'r', encoding='utf-8') as f:
        lines = len(f.readlines())
    return lines >= min_lines


# === JSON产物检查 ===
PRODUCTS_DIR = PROJECT_ROOT / 'data' / 'products'
SCHEMA_DIR = PROJECT_ROOT / 'data' / 'products' / 'schema'


def check_json_product(date_str: str, stage: str, product_file: str, schema_file: str | None) -> dict:
    """检查JSON产物存在性和基础合规性"""
    product_path = PRODUCTS_DIR / date_str / product_file

    # 1. 文件存在性
    if not product_path.exists():
        return {
            'name': f'{stage}-JSON产物',
            'status': 'MISSING',
            'error': f'JSON产物不存在: {product_path}',
            'detail': '产物JSON是Q1-Q5流水线强制输出，缺失=禁止交付'
        }

    # 2. 基础解析
    try:
        data = json.loads(product_path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as e:
        return {
            'name': f'{stage}-JSON产物',
            'status': 'FAIL',
            'error': f'JSON解析失败: {e}',
            'detail': f'文件: {product_path}'
        }
    except Exception as e:
        return {
            'name': f'{stage}-JSON产物',
            'status': 'FAIL',
            'error': f'读取失败: {e}',
            'detail': f'文件: {product_path}'
        }

    # 3. 基础字段检查（不依赖jsonschema库，手动检查）
    missing_fields = []
    required_base = ['stage', 'version', 'date', 'gate_result']
    for field in required_base:
        if field not in data:
            missing_fields.append(field)

    # stage特定字段
    stage_specific = {
        'Q1': ['macro_rating', 'position_coefficient', 'predictions'],
        'Q2': ['focus_sectors', 'sector_scores'],
        'Q3': ['recommended_stocks'],
        'Q4': ['audit_results'],
    }
    for field in stage_specific.get(stage, []):
        if field not in data:
            missing_fields.append(field)

    # gate_result结构检查
    gate_result = data.get('gate_result', {})
    if not isinstance(gate_result, dict):
        missing_fields.append('gate_result(非对象)')
    else:
        for gf in ['verdict', 'score', 'max_score']:
            if gf not in gate_result:
                missing_fields.append(f'gate_result.{gf}')

    if missing_fields:
        return {
            'name': f'{stage}-JSON产物字段完整性',
            'status': 'FAIL',
            'error': f'缺少必填字段: {", ".join(missing_fields)}',
            'detail': f'文件: {product_path}'
        }

    # 4. schema文件存在性检查（信息级）
    schema_detail = ''
    if schema_file:
        schema_path = PROJECT_ROOT / schema_file
        if not schema_path.exists():
            schema_detail = f'[WARN] schema文件缺失: {schema_path}'

    return {
        'name': f'{stage}-JSON产物',
        'status': 'PASS',
        'error': None,
        'detail': f'文件存在, 字段完整. {schema_detail}'
    }


def check_all_json_products(date_str: str) -> list:
    """检查所有Q1-Q5 JSON产物"""
    items = []
    for name, config in REQUIRED_REPORTS.items():
        stage = name.split('_')[0]  # Q1, Q2, Q3, Q4
        product_file = config.get('product')
        schema_file = config.get('schema')
        if product_file:
            items.append(check_json_product(date_str, stage, product_file, schema_file))
    return items


def check_workflow_discipline(date_str: str) -> list:
    """检查工作流纪律：调研产物 + 规划文件"""
    items = []
    
    # 检查调研产物
    research_file = Path(f'D:/StockAI/data/progress/research_{date_str}.json')
    has_research = research_file.exists()
    items.append({
        'name': '工作流纪律-调研产物',
        'status': 'PASS' if has_research else 'WARNING',
        'error': None if has_research else f'调研产物缺失: {research_file}（可选，不影响交付）',
        'detail': f'文件存在: {has_research}'
    })
    
    # 检查规划文件
    plan_file = Path(f'D:/StockAI/data/progress/plan_{date_str}.md')
    has_plan = plan_file.exists()
    items.append({
        'name': '工作流纪律-规划文件',
        'status': 'PASS' if has_plan else 'WARNING',
        'error': None if has_plan else f'规划文件缺失: {plan_file}（可选，不影响交付）',
        'detail': f'文件存在: {has_plan}'
    })
    
    # 检查调研摘要内容（如果存在）
    if has_research:
        try:
            import json
            with open(research_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            has_scope = 'scope' in data or '调研范围' in str(data)
            has_findings = 'findings' in data or '关键发现' in str(data)
            has_sources = 'sources' in data or '数据源' in str(data)
            items.append({
                'name': '工作流纪律-调研内容完整性',
                'status': 'PASS' if (has_scope and has_findings and has_sources) else 'WARNING',
                'error': None if (has_scope and has_findings and has_sources) else '调研摘要缺少scope/findings/sources字段',
                'detail': f'scope={has_scope}, findings={has_findings}, sources={has_sources}'
            })
        except Exception as e:
            items.append({
                'name': '工作流纪律-调研内容完整性',
                'status': 'FAIL',
                'error': f'调研文件解析失败: {e}',
                'detail': ''
            })
    
    return items


def _extract_section(content: str, start_marker: str, end_markers: list = None) -> str:
    """提取报告中指定标记之间的文本块"""
    start = content.find(start_marker)
    if start == -1:
        return ''
    start += len(start_marker)
    if end_markers:
        end = len(content)
        for em in end_markers:
            pos = content.find(em, start)
            if pos != -1 and pos < end:
                end = pos
        return content[start:end]
    return content[start:]


def _count_checkboxes(section: str) -> int:
    """统计区域内的勾选框数量"""
    return section.count('- [ ]') + section.count('- [x]') + section.count('- [X]')


def check_execution_evidence(report_path: Path, q_stage: str) -> dict:
    """检查报告末尾是否包含执行证据块（结构深度检查，非关键词检查）"""
    try:
        with open(report_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 1. 检查执行证据块是否存在（有开始标记+至少3行内容）
        ev_section = _extract_section(content, '执行证据：', ['---', '## '])
        has_evidence_block = len(ev_section.strip()) > 30  # 至少30字符，排除空壳
        
        # 2. 检查门控结果是否有具体结论（非空）
        gate_section = _extract_section(content, '门控结果：', ['\n- ', '\n\n'])
        has_gate_conclusion = 'PASS' in gate_section or 'FAIL' in gate_section or '有FAIL' in gate_section
        
        missing = []
        if not has_evidence_block:
            missing.append('执行证据块缺失或内容不足')
        if not has_gate_conclusion:
            missing.append('门控结果无具体结论')
        
        return {
            'name': f'{q_stage}-执行证据与内容深度',
            'status': 'PASS' if not missing else 'FAIL',
            'error': None if not missing else f'问题: {"; ".join(missing)}',
            'detail': f'执行证据块: {has_evidence_block}'
        }
    except Exception as e:
        return {
            'name': f'{q_stage}-执行证据与内容深度',
            'status': 'FAIL',
            'error': f'检查异常: {e}',
            'detail': ''
        }


class DisciplineChecker:
    """执行纪律检查器 — 质量优先执行纪律_v2.0"""

    def __init__(self, report_text: str, q_stage: str = ''):
        self.report_text = report_text
        self.q_stage = q_stage
        self.evidence = self._parse_evidence_block()

    def _parse_evidence_block(self) -> dict:
        """从执行证据块中提取量化指标"""
        ev_section = _extract_section(self.report_text, '执行证据：', ['---', '## '])
        evidence = {
            'parallel_agents': 0,
            'web_searches': 0,
            'sequentialthinking_steps': 0,
            'gate_result': '',
        }
        for line in ev_section.split('\n'):
            line = line.strip()
            if 'parallel_agents' in line:
                evidence['parallel_agents'] = self._extract_int(line)
            elif 'web_searches' in line:
                evidence['web_searches'] = self._extract_int(line)
            elif 'sequentialthinking_steps' in line:
                evidence['sequentialthinking_steps'] = self._extract_int(line)
            elif 'gate_result' in line:
                evidence['gate_result'] = line.split(':', 1)[-1].strip() if ':' in line else line
        return evidence

    def _extract_int(self, line: str) -> int:
        """从行中提取第一个整数"""
        match = re.search(r'\d+', line)
        return int(match.group()) if match else 0

    def check_execution_evidence(self) -> dict:
        """检查是否包含执行证据块"""
        has_block = '执行证据：' in self.report_text
        return {
            'name': f'{self.q_stage}-执行证据块存在性',
            'status': 'PASS' if has_block else 'FAIL',
            'error': None if has_block else '报告末尾未找到执行证据块',
            'detail': f'执行证据块存在: {has_block}'
        }

    def check_parallel_execution(self) -> dict:
        """检查并行执行（所有Q阶段报告默认涉及多文件任务）"""
        count = self.evidence.get('parallel_agents', 0)
        return {
            'name': f'{self.q_stage}-并行执行检查',
            'status': 'PASS' if count >= 1 else 'FAIL',
            'error': None if count >= 1 else f'parallel_agents={count}，多文件任务应 >= 1',
            'detail': f'parallel_agents: {count}'
        }

    def check_web_search(self) -> dict:
        """检查联网搜索（所有Q阶段涉及事实）"""
        count = self.evidence.get('web_searches', 0)
        return {
            'name': f'{self.q_stage}-联网搜索检查',
            'status': 'PASS' if count >= 1 else 'FAIL',
            'error': None if count >= 1 else f'web_searches={count}，事实类任务应 >= 1',
            'detail': f'web_searches: {count}'
        }

    def check_sequential_thinking(self) -> dict:
        """检查深度思考（所有Q阶段涉及判断）"""
        count = self.evidence.get('sequentialthinking_steps', 0)
        return {
            'name': f'{self.q_stage}-深度思考检查',
            'status': 'PASS' if count >= 1 else 'FAIL',
            'error': None if count >= 1 else f'sequentialthinking_steps={count}，判断类任务应 >= 1',
            'detail': f'sequentialthinking_steps: {count}'
        }

    def run_all(self) -> list:
        """运行全部纪律检查"""
        return [
            self.check_execution_evidence(),
            self.check_parallel_execution(),
            self.check_web_search(),
            self.check_sequential_thinking(),
        ]


def run_checklist(date_str: str) -> dict:
    """运行完整自检"""
    results = {
        'date': date_str,
        'timestamp': datetime.now().isoformat(),
        'items': [],
        'total': 0,
        'passed': 0,
        'failed': 0,
        'missing': 0,
    }
    
    # === JSON产物检查（P0: 产物JSON完整性验证）===
    json_items = check_all_json_products(date_str)
    for item in json_items:
        results['total'] += 1
        results['items'].append(item)
        if item['status'] == 'PASS':
            results['passed'] += 1
        elif item['status'] in ('FAIL', 'MISSING'):
            results['failed'] += 1

    # === 工作流纪律检查（新增，优先级最高）===
    discipline_items = check_workflow_discipline(date_str)
    for item in discipline_items:
        results['total'] += 1
        results['items'].append(item)
        if item['status'] == 'PASS':
            results['passed'] += 1
        elif item['status'] == 'FAIL':
            results['failed'] += 1
        # WARNING 不计入失败，但会记录
    
    
    for name, config in REQUIRED_REPORTS.items():
        item = {'name': name, 'status': 'CHECKING'}
        results['total'] += 1
        
        # 1. 检查文件是否存在
        report = find_report(date_str, config['pattern'])
        if not report:
            item['status'] = 'MISSING'
            item['error'] = f'报告不存在: {config["pattern"]}'
            results['missing'] += 1
            results['items'].append(item)
            continue
        
        item['path'] = str(report)
        item['lines'] = 0
        
        # 2. 统计行数（信息性，v2.1已删除行数强制要求）
        with open(report, 'r', encoding='utf-8') as f:
            lines = len(f.readlines())
        item['lines'] = lines
        
        # 3. 运行门控
        gate_args = config.get('gate_args')
        gate_result = run_gate(config['gate'], report, gate_args)
        item['gate_score'] = gate_result.get('score', 'N/A')
        item['gate_verdict'] = gate_result.get('verdict', 'N/A')
        
        if not gate_result['ok']:
            item['status'] = 'FAIL'
            item['error'] = f'门控未通过: {gate_result.get("verdict", "UNKNOWN")}'
            results['failed'] += 1
            results['items'].append(item)
            continue
        
        # 4. 执行证据检查（v2.0新增）
        q_stage = name.split('_')[0]  # Q1, Q2, Q3, Q4
        ev_result = check_execution_evidence(report, q_stage)
        results['total'] += 1
        results['items'].append(ev_result)
        if ev_result['status'] == 'PASS':
            results['passed'] += 1
        else:
            results['failed'] += 1
        
        # 4.1 执行纪律检查（v2.1新增）
        with open(report, 'r', encoding='utf-8') as f:
            report_text = f.read()
        dc = DisciplineChecker(report_text, q_stage)
        for di in dc.run_all():
            results['total'] += 1
            results['items'].append(di)
            if di['status'] == 'PASS':
                results['passed'] += 1
            else:
                results['failed'] += 1
        
        # 最终判定
        item['status'] = 'PASS'
        results['passed'] += 1
        results['items'].append(item)
    
    # === 流水线质量门控（v1.1新增，一键运行全部防错检查）===
    pipeline_result = check_pipeline_quality_gate(date_str)
    results['total'] += 1
    results['items'].append(pipeline_result)
    if pipeline_result['status'] == 'PASS':
        results['passed'] += 1
    elif pipeline_result['status'] == 'FAIL':
        results['failed'] += 1
    # WARNING 不计入失败
    
    return results


def check_pipeline_quality_gate(date_str: str) -> dict:
    """运行自动化流水线质量门控（tools/pipeline_quality_gate.py的封装）。"""
    pipeline_script = PROJECT_ROOT / "tools" / "pipeline_quality_gate.py"
    if not pipeline_script.exists():
        return {
            'name': 'PipelineQualityGate-自动化防错检查',
            'status': 'FAIL',
            'error': f'脚本不存在: {pipeline_script}',
            'detail': '请确认 tools/pipeline_quality_gate.py 已部署'
        }
    
    import subprocess
    import json
    
    output_file = PROJECT_ROOT / "data" / "tmp" / f"pipeline_gate_{date_str}.json"
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    try:
        result = subprocess.run(
            [sys.executable, str(pipeline_script), "--date", date_str, "--output", str(output_file)],
            capture_output=True, text=True, timeout=120, encoding='utf-8'
        )
        
        # 读取JSON输出
        if output_file.exists():
            gate_data = json.loads(output_file.read_text(encoding='utf-8'))
            summary = gate_data.get('summary', {})
            total_p0 = summary.get('total_p0_issues', 0)
            total_p1 = summary.get('total_p1_issues', 0)
            status = summary.get('delivery_status', 'UNKNOWN')
            
            if status == 'PASS':
                return {
                    'name': 'PipelineQualityGate-自动化防错检查',
                    'status': 'PASS',
                    'error': None,
                    'detail': f'全部通过 (P0={total_p0}, P1={total_p1})'
                }
            elif status == 'BLOCKED':
                # 收集前3个P0问题
                p0_list = []
                for sr in gate_data.get('stage_results', []):
                    for issue in sr.get('p0_issues', [])[:2]:
                        p0_list.append(f"[{sr['stage']}] {issue}")
                p0_summary = '; '.join(p0_list[:3]) + ('...' if len(p0_list) > 3 else '')
                return {
                    'name': 'PipelineQualityGate-自动化防错检查',
                    'status': 'FAIL',
                    'error': f'存在{total_p0}个P0问题: {p0_summary}',
                    'detail': f'P0={total_p0}, P1={total_p1}, 详见 {output_file}'
                }
            else:  # WARNING
                return {
                    'name': 'PipelineQualityGate-自动化防错检查',
                    'status': 'WARNING',
                    'error': None,
                    'detail': f'存在{total_p1}个P1警告 (P0={total_p0})'
                }
        else:
            return {
                'name': 'PipelineQualityGate-自动化防错检查',
                'status': 'FAIL',
                'error': '脚本未生成输出文件',
                'detail': f'stdout: {result.stdout[:500]}, stderr: {result.stderr[:500]}'
            }
            
    except subprocess.TimeoutExpired:
        return {
            'name': 'PipelineQualityGate-自动化防错检查',
            'status': 'FAIL',
            'error': '检查超时(>120秒)',
            'detail': '流水线质量门控运行超时，请手动检查'
        }
    except Exception as e:
        return {
            'name': 'PipelineQualityGate-自动化防错检查',
            'status': 'FAIL',
            'error': f'运行异常: {e}',
            'detail': traceback.format_exc()
        }


def print_report(results: dict) -> str:
    """生成ASCII自检报告"""
    lines = []
    lines.append("=" * 70)
    lines.append(f"交付前强制自检报告 — 日期: {results['date']}")
    lines.append(f"检查时间: {results['timestamp']}")
    lines.append("=" * 70)
    lines.append("")
    
    for item in results['items']:
        status_icon = {'PASS': '[PASS]', 'FAIL': '[FAIL]', 'MISSING': '[MISS]', 'CHECKING': '[...]', 'WARNING': '[WARN]'}.get(item['status'], '[?]')
        lines.append(f"{status_icon} {item['name']}")
        if 'path' in item:
            lines.append(f"   文件: {item['path']}")
            lines.append(f"   行数: {item.get('lines', 0)}")
        if 'gate_score' in item:
            lines.append(f"   门控: {item['gate_score']} | {item['gate_verdict']}")
        if 'detail' in item:
            lines.append(f"   详情: {item['detail']}")
        if 'error' in item and item['error']:
            lines.append(f"   错误: {item['error']}")
        lines.append("")
    
    lines.append("=" * 70)
    lines.append(f"总计: {results['total']} 项 | 通过: {results['passed']} | 失败: {results['failed']} | 缺失: {results['missing']}")
    
    if results['failed'] > 0 or results['missing'] > 0:
        lines.append("")
        lines.append("[FAIL] [FAIL] [FAIL] 自检未通过，禁止交付！必须修复以下问题：")
        for item in results['items']:
            if item['status'] in ('FAIL', 'MISSING'):
                lines.append(f"   - {item['name']}: {item.get('error', '未知错误')}")
        lines.append("")
        lines.append("修复后必须重新运行本脚本，直到全部通过方可交付。")
    else:
        lines.append("")
        lines.append("[PASS] [PASS] [PASS] 全部通过，允许交付。")
    
    lines.append("=" * 70)
    return '\n'.join(lines)


def main():
    if len(sys.argv) < 2:
        date_str = datetime.now().strftime('%Y-%m-%d')
    else:
        date_str = sys.argv[1]
    
    results = run_checklist(date_str)
    report = print_report(results)
    print(report)
    
    # 写入日志
    log_dir = GATE_DIR / 'logs'
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f'delivery_checklist_{date_str}_{datetime.now().strftime("%H%M%S")}.txt'
    with open(log_path, 'w', encoding='utf-8') as f:
        f.write(report)
    
    # 失败时返回非0退出码
    if results['failed'] > 0 or results['missing'] > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == '__main__':
    main()
