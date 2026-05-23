#!/usr/bin/env python3
"""
估值模型管理器 v1.0
CRUD操作 + 动态调整 + 版本管理

用法:
    python tools/valuation_model_manager.py --list
    python tools/valuation_model_manager.py --get 京东方A 000725
    python tools/valuation_model_manager.py --create 京东方A 000725 --method PB-ROE --sector 面板显示
    python tools/valuation_model_manager.py --update 京东方A 000725 --param pe 12.5
    python tools/valuation_model_manager.py --audit 京东方A 000725
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from typing import Optional


BASE_PATH = Path('D:/StockAI/金融分析知识库/估值模型库')
README_PATH = BASE_PATH / 'README.md'
VERSION_HISTORY_PATH = BASE_PATH / '估值模型版本历史'


def _model_dir(stock_name: str, stock_code: str, sector: str = None) -> Path:
    """获取标的模型目录"""
    if sector:
        return BASE_PATH / '行业估值模型' / sector / '标的估值模型'
    # 尝试从README索引查找行业
    return BASE_PATH / '行业估值模型'


def _find_model_file(stock_name: str, stock_code: str) -> Optional[Path]:
    """查找标的的估值模型文件"""
    pattern = f'{stock_name}_{stock_code}_估值模型_v*.md'
    for industry_dir in (BASE_PATH / '行业估值模型').glob('*'):
        model_dir = industry_dir / '标的估值模型'
        if model_dir.exists():
            matches = list(model_dir.glob(pattern))
            if matches:
                return sorted(matches)[-1]  # 返回最新版本
    return None


def _parse_model_version(filepath: Path) -> tuple[str, str]:
    """解析模型版本号"""
    m = re.search(r'_v(\d+)\.(\d+)\.md$', filepath.name)
    if m:
        return m.group(1), m.group(2)
    return '0', '0'


def _bump_version(major: str, minor: str, bump_type: str = 'minor') -> str:
    """版本号递增"""
    if bump_type == 'major':
        return f'{int(major)+1}.0'
    return f'{major}.{int(minor)+1}'


def list_models():
    """列出所有估值模型"""
    models = []
    for industry_dir in (BASE_PATH / '行业估值模型').glob('*'):
        model_dir = industry_dir / '标的估值模型'
        if model_dir.exists():
            for model_file in model_dir.glob('*_估值模型_v*.md'):
                name, code = re.match(r'(.+)_(\d{6})_', model_file.stem).groups()
                major, minor = _parse_model_version(model_file)
                models.append({
                    'name': name,
                    'code': code,
                    'industry': industry_dir.name,
                    'version': f'v{major}.{minor}',
                    'path': str(model_file).replace('D:/StockAI/', ''),
                })
    return models


def get_model(stock_name: str, stock_code: str) -> Optional[dict]:
    """读取估值模型"""
    model_file = _find_model_file(stock_name, stock_code)
    if not model_file:
        return None
    
    with open(model_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 解析关键字段
    result = {
        'name': stock_name,
        'code': stock_code,
        'path': str(model_file).replace('D:/StockAI/', ''),
        'version': 'v' + '.'.join(_parse_model_version(model_file)),
        'content': content,
    }
    
    # 提取元数据
    for line in content.split('\n')[:30]:
        if '创建日期' in line:
            result['created_date'] = re.search(r'(\d{4}-\d{2}-\d{2})', line)
        if '最后审核日期' in line:
            m = re.search(r'(\d{4}-\d{2}-\d{2})', line)
            if m:
                result['last_audit_date'] = m.group(1)
        if '模型状态' in line:
            m = re.search(r'\[(\w+)\]', line)
            if m:
                result['status'] = m.group(1)
        if '"求"评级' in line:
            m = re.search(r'[[STAR][WARN]]+', line)
            if m:
                result['qiu_rating'] = m.group(0)
    
    return result


def check_parameter_ttl(model: dict) -> list[dict]:
    """检查参数时效性"""
    from config import ralph_config  # 如果可用
    
    # 默认TTL（天）
    ttl_rules = {
        '总股本': 90,
        '预测净利润Y1': 30,
        '预测净利润Y3': 30,
        '合理PE': 30,
        'WACC': 60,
        '永续增长率': 90,
        '宏观风险调整因子': 7,
        '治理折价率': 365,
    }
    
    expired = []
    content = model.get('content', '')
    last_audit = model.get('last_audit_date')
    
    if not last_audit:
        return [{'param': '全部', 'days_old': '未知', 'ttl': '未知', 'expired': True}]
    
    try:
        last_date = datetime.strptime(last_audit, '%Y-%m-%d')
        days_old = (datetime.now() - last_date).days
    except ValueError:
        return []
    
    for param, ttl in ttl_rules.items():
        if param in content:
            if days_old > ttl:
                expired.append({
                    'param': param,
                    'days_old': days_old,
                    'ttl': ttl,
                    'expired': True,
                })
    
    return expired


def check_governance_dynamic_adjustment(model: dict) -> dict:
    """检查治理折价率动态调整"""
    content = model.get('content', '')
    last_audit = model.get('last_audit_date')
    
    result = {
        'needs_adjustment': False,
        'current_discount': None,
        'suggested_discount': None,
        'reason': '',
    }
    
    # 提取当前治理折价率
    m = re.search(r'治理折价率\s*[:＝]?\s*(\d+)%', content)
    if m:
        result['current_discount'] = int(m.group(1))
    
    if not last_audit:
        return result
    
    try:
        last_date = datetime.strptime(last_audit, '%Y-%m-%d')
        days_old = (datetime.now() - last_date).days
    except ValueError:
        return result
    
    if days_old > 365 and result['current_discount'] is not None:
        result['needs_adjustment'] = True
        result['suggested_discount'] = min(result['current_discount'] + 5, 50)
        result['reason'] = f'距离上次审核{days_old}天，超过365天，建议上浮5%'
    
    return result


def create_model(stock_name: str, stock_code: str, method: str, sector: str,
                 qiu_rating: str = '[STAR][STAR][STAR]', moat_type: str = '规模'):
    """创建新估值模型"""
    industry_dir = BASE_PATH / '行业估值模型' / sector
    model_dir = industry_dir / '标的估值模型'
    model_dir.mkdir(parents=True, exist_ok=True)
    
    version = '1.0'
    filename = f'{stock_name}_{stock_code}_估值模型_v{version}.md'
    filepath = model_dir / filename
    
    # 创建模型文件（基于方法论模板）
    method_template = BASE_PATH / '估值方法论目录'
    # 简化：创建基础框架
    content = f"""# {stock_name}（{stock_code}）估值模型 v{version}

**创建日期**: {datetime.now().strftime('%Y-%m-%d')}
**最后审核日期**: {datetime.now().strftime('%Y-%m-%d')}
**估值方法论**: {method}
**适用行业**: {sector}
**产业链位置**: 中游制造
**"求"评级**: {qiu_rating}
**护城河类型**: {moat_type}
**模型状态**: [草稿]

---

## 待填充

该模型由Q3 R1创建，待Q4审核后完善。

---

## 审核历史

| 轮次 | 日期 | 审核类型 | 发现问题 | 修正内容 | 审核人 |
|------|------|---------|---------|---------|--------|
| R1 | {datetime.now().strftime('%Y-%m-%d')} | 首次创建 | — | — | Agent |
"""
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    
    return {'status': 'created', 'path': str(filepath), 'version': f'v{version}'}


def main():
    parser = argparse.ArgumentParser(description='估值模型管理器')
    parser.add_argument('--list', action='store_true', help='列出所有模型')
    parser.add_argument('--get', nargs=2, metavar=('NAME', 'CODE'), help='读取模型')
    parser.add_argument('--create', nargs=2, metavar=('NAME', 'CODE'), help='创建模型')
    parser.add_argument('--method', help='估值方法论')
    parser.add_argument('--sector', help='所属行业')
    parser.add_argument('--audit', nargs=2, metavar=('NAME', 'CODE'), help='审核模型（检查时效性和动态调整）')
    
    args = parser.parse_args()
    
    if args.list:
        models = list_models()
        print(json.dumps(models, ensure_ascii=False, indent=2))
    
    elif args.get:
        model = get_model(args.get[0], args.get[1])
        if model:
            print(json.dumps({k: v for k, v in model.items() if k != 'content'}, 
                           ensure_ascii=False, indent=2))
        else:
            print('模型未找到')
    
    elif args.create:
        if not args.method or not args.sector:
            print('--create 需要 --method 和 --sector')
            return
        result = create_model(args.create[0], args.create[1], args.method, args.sector)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    
    elif args.audit:
        model = get_model(args.audit[0], args.audit[1])
        if not model:
            print('模型未找到')
            return
        
        expired = check_parameter_ttl(model)
        gov_adj = check_governance_dynamic_adjustment(model)
        
        print('参数时效性检查:')
        for item in expired:
            print(f"  {'[FAIL]' if item['expired'] else '[PASS]'} {item['param']}: {item['days_old']}天 (TTL:{item['ttl']}天)")
        
        print('\n治理折价率动态调整:')
        if gov_adj['needs_adjustment']:
            print(f"  [WARN] 需要调整: {gov_adj['current_discount']}% → {gov_adj['suggested_discount']}%")
            print(f"     原因: {gov_adj['reason']}")
        else:
            print(f"  [PASS] 无需调整 (当前: {gov_adj['current_discount']}%)")


if __name__ == '__main__':
    main()
