#!/usr/bin/env python3
"""
报告解析自动生成产物脚本
从Q1-Q5的Markdown报告中提取关键字段，自动生成产物JSON

用法:
    python tools/extract_outputs.py --stage Q1 --report 报告/2026-05-21/指数方向预测_xxx.md --output data/summary/q1_output_2026-05-21.json
    python tools/extract_outputs.py --auto --date 2026-05-21
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from datetime import datetime


# ==================== 契约字段定义 ====================
# 产物契约规范：配置/产物契约规范.md
REQUIRED_Q1_FIELDS = ['date', 'macro_rating', 'position_coefficient', 'risk_state', 'market_stage', 'report_path']
REQUIRED_Q2_FIELDS = ['date', 'recommended_sectors', 'report_path']
REQUIRED_Q3_FIELDS = ['date', 'recommended_stocks', 'governance_risk_triggered', 'valuation_model_source', 'report_path']
REQUIRED_Q4_FIELDS = ['date', 'final_recommendations', 'audit_tier', 'report_path']
REQUIRED_Q5_FIELDS = ['date', 'deviation_record', 'valuation_model_feedback', 'report_path']


# ==================== 通用工具函数 ====================

def extract_between(text: str, start: str, end: str = None) -> str:
    """提取start和end标记之间的文本"""
    s = text.find(start)
    if s == -1:
        return ''
    s += len(start)
    if end:
        e = text.find(end, s)
        if e == -1:
            return text[s:].strip()
        return text[s:e].strip()
    return text[s:].strip()


def _normalize_path(report_path: Path) -> str:
    """统一路径格式为相对路径（正斜杠）"""
    return str(report_path).replace('\\', '/').replace('D:/StockAI/', '')


def _base_output(report_path: Path, date_str: str) -> dict:
    """产物基础字段"""
    return {
        'date': date_str,
        'report_path': _normalize_path(report_path),
        'extracted_at': datetime.now().isoformat(),
        'extractor_version': '1.5',
        '_note': '下游Agent可直接读取本产物，或从报告原文提取更多细节',
    }


# ==================== Q1 提取函数 ====================

def extract_macro_rating(text: str) -> str:
    """从Q1报告中提取宏观评级
    
    修复历史：v1.2修复了字符类正则语法错误和表格干扰问题
    """
    # 方法1：匹配 `**宏观评级**: 偏空` 格式（最可靠，报告结论区）
    m = re.search(r'\*?\*?宏观评级\*?\*?[：:]\s*(强烈偏多|偏多|中性|偏空|强烈偏空)', text)
    if m:
        return m.group(1).strip()
    
    # 方法2：匹配 `MacroScore = -1.2 → 宏观偏空` 格式
    m = re.search(r'MacroScore\s*[=＝]\s*[+-]?\d+\.?\d*\s*[-→]\s*(宏观顺风|宏观温和偏多|宏观中性|宏观偏空|宏观逆风)', text)
    if m:
        state = m.group(1).strip()
        mapping = {'宏观顺风': '强烈偏多', '宏观温和偏多': '偏多', '宏观中性': '中性', '宏观偏空': '偏空', '宏观逆风': '强烈偏空'}
        return mapping.get(state, '中性')
    
    # 方法3：在"仓位建议"附近搜索结论（避免匹配到映射表中的所有选项）
    # 搜索"仓位建议"标题之后的内容，找到第一个出现的评级
    position_section = extract_between(text, '仓位建议', '---')
    if not position_section:
        position_section = extract_between(text, '### 4.2', '---')
    if position_section:
        for rating in ['强烈偏空', '强烈偏多', '偏空', '偏多', '中性']:
            if rating in position_section:
                return rating
    
    # 方法4：搜索"风险状态"映射后的结论
    m = re.search(r'风险状态[：:]\s*(宏观顺风|宏观温和偏多|宏观中性|宏观偏空|宏观逆风)', text)
    if m:
        state = m.group(1).strip()
        mapping = {'宏观顺风': '强烈偏多', '宏观温和偏多': '偏多', '宏观中性': '中性', '宏观偏空': '偏空', '宏观逆风': '强烈偏空'}
        return mapping.get(state, '中性')
    
    return '中性'


def extract_position_coefficient(text: str, macro_rating: str = None) -> float:
    """从Q1报告中提取仓位系数
    
    优先直接从文本提取具体数值，其次从宏观评级映射
    """
    # 方法1：直接匹配 `**仓位系数**: 0.40` 格式
    m = re.search(r'\*?\*?仓位系数\*?\*?[：:]\s*(0\.\d{1,2}|1\.00?)', text)
    if m:
        return float(m.group(1))
    
    # 方法2：从宏观评级映射
    if macro_rating is None:
        macro_rating = extract_macro_rating(text)
    mapping = {
        '强烈偏多': 1.00,
        '偏多': 0.85,
        '中性': 0.60,
        '偏空': 0.40,
        '强烈偏空': 0.20,
    }
    return mapping.get(macro_rating, 0.60)


def extract_support_resistance(text: str) -> dict:
    """从Q1报告中提取支撑压力位 (v1.5修复)
    
    支持两种格式：
    1. 表格格式：| 支撑1 | 4077 |
    2. 列表格式：- S1（近期低点）：4077点
    """
    def _parse(val: str) -> float:
        return float(val.replace(',', ''))
    
    supports = []
    resistances = []
    
    # 方法1：表格格式 | 支撑1 | 4077 |
    table_supports = re.findall(r'\|\s*支撑\d*\s*\|\s*([\d,]+(?:\.\d+)?)\s*\|', text)
    table_resistances = re.findall(r'\|\s*压力\d*\s*\|\s*([\d,]+(?:\.\d+)?)\s*\|', text)
    if table_supports:
        supports = [_parse(x) for x in table_supports[:3]]
    if table_resistances:
        resistances = [_parse(x) for x in table_resistances[:3]]
    
    # 方法2：列表格式 - S1（近期低点）：4077点 或 **支撑位**：\n- S1: 4077
    if not supports:
        # 在"支撑位"到"压力位"之间提取所有数字
        support_section = extract_between(text, '**支撑位**', '**压力位**')
        if not support_section:
            support_section = extract_between(text, '支撑位：', '压力位')
        if support_section:
            nums = re.findall(r'[：:]\s*约?\s*([\d,]+(?:\.\d+)?)\s*(?:点|元|美元)?', support_section)
            if not nums:
                nums = re.findall(r'(?:约|约等于|≈)\s*([\d,]+(?:\.\d+)?)', support_section)
            if not nums:
                nums = re.findall(r'\b([\d,]{3,5}(?:\.\d+)?)\b', support_section)
            supports = [_parse(x) for x in nums[:3]]
    
    if not resistances:
        # 在"压力位"到下一个"---"或"##"之间提取所有数字
        pressure_section = extract_between(text, '**压力位**', '---')
        if not pressure_section:
            pressure_section = extract_between(text, '压力位：', '---')
        if pressure_section:
            nums = re.findall(r'[：:]\s*约?\s*([\d,]+(?:\.\d+)?)\s*(?:点|元|美元)?', pressure_section)
            if not nums:
                nums = re.findall(r'(?:约|约等于|≈)\s*([\d,]+(?:\.\d+)?)', pressure_section)
            if not nums:
                nums = re.findall(r'\b([\d,]{3,5}(?:\.\d+)?)\b', pressure_section)
            resistances = [_parse(x) for x in nums[:3]]
    
    return {
        'support_levels': supports,
        'resistance_levels': resistances,
    }


def extract_macroscore(text: str) -> float:
    """从Q1报告中提取MacroScore"""
    m = re.search(r'MacroScore\s*[=＝]\s*([+-]?\d+\.?\d*)', text)
    if m:
        return float(m.group(1))
    if '宏观顺风' in text:
        return 2.5
    elif '宏观温和偏多' in text:
        return 1.0
    elif '宏观中性' in text:
        return 0.0
    elif '宏观偏空' in text:
        return -1.0
    elif '宏观逆风' in text:
        return -2.5
    return 0.0


def extract_risk_state(text: str) -> str:
    """从Q1报告中提取风险状态"""
    for state in ['宏观顺风', '宏观温和偏多', '宏观中性', '宏观偏空', '宏观逆风']:
        if state in text:
            return state
    return '宏观中性'


def extract_market_stage(text: str) -> str:
    """从Q1报告中提取市场阶段判定"""
    stages = ['恐慌期', '恢复期', '趋势期', '过热期', '衰退期']
    # 优先在"市场阶段"标题附近搜索
    stage_section = extract_between(text, '市场阶段', '---')
    if not stage_section:
        stage_section = extract_between(text, '### 1.1', '###')
    if stage_section:
        for stage in stages:
            if stage in stage_section:
                return stage
    # 全文搜索
    for stage in stages:
        if stage in text:
            return stage
    return '趋势期'


def extract_macro_probability(text: str) -> dict:
    """从Q1报告中提取V4宏观概率输出"""
    prob = {
        'up_1m': None,
        'up_3m': None,
        'up_6m': None,
        'model_version': 'V4.0',
        'calibration_date': None,
    }
    # 尝试匹配概率表格或文本
    m1 = re.search(r'1个月.*?上涨概率.*?([\d.]+)', text)
    if m1:
        prob['up_1m'] = float(m1.group(1))
    m3 = re.search(r'3个月.*?上涨概率.*?([\d.]+)', text)
    if m3:
        prob['up_3m'] = float(m3.group(1))
    m6 = re.search(r'6个月.*?上涨概率.*?([\d.]+)', text)
    if m6:
        prob['up_6m'] = float(m6.group(1))
    # 如果没有明确概率，尝试从宏观评级映射
    if prob['up_1m'] is None:
        rating = extract_macro_rating(text)
        mapping = {'强烈偏多': 0.65, '偏多': 0.55, '中性': 0.50, '偏空': 0.45, '强烈偏空': 0.35}
        prob['up_1m'] = mapping.get(rating, 0.50)
        prob['up_3m'] = prob['up_1m']
        prob['up_6m'] = prob['up_1m']
    # 提取校准日期
    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', text)
    if date_match:
        prob['calibration_date'] = date_match.group(1)
    return prob


def extract_assumptions(text: str) -> list:
    """从Q1报告中提取假设锚定表 (v1.5修复)
    
    支持两种格式：
    1. 6列表格：| Q1-A1 | 假设 | 来源 | L2 | 翻转阈值 | 当前证据 |
    2. 7列表格：| Q1-A1 | 假设 | 当前证据 | 来源 | L2 | 翻转阈值 | 若破坏影响 |
    """
    assumptions = []
    
    # 方法1：尝试7列格式（先尝试更完整的格式）
    # | Q1-A1 | 假设内容 | 当前证据 | 来源 | L2 | 翻转阈值 | 若破坏影响 |
    rows_7col = re.findall(
        r'\|\s*(Q1-A\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(L\d)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|',
        text
    )
    for id_, content, evidence, source, level, flip, _impact in rows_7col:
        assumptions.append({
            'id': id_.strip(),
            'assumption': content.strip(),
            'source': source.strip(),
            'validation_level': level.strip(),
            'flip_threshold': flip.strip(),
            'current_evidence': evidence.strip(),
        })
    
    if assumptions:
        return assumptions
    
    # 方法2：6列格式 | Q1-A1 | 假设 | 来源 | L2 | 翻转阈值 | 当前证据 |
    rows_6col = re.findall(
        r'\|\s*(Q1-A\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(L\d)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|',
        text
    )
    for id_, content, source, level, flip, evidence in rows_6col:
        assumptions.append({
            'id': id_.strip(),
            'assumption': content.strip(),
            'source': source.strip(),
            'validation_level': level.strip(),
            'flip_threshold': flip.strip(),
            'current_evidence': evidence.strip(),
        })
    
    return assumptions


def extract_q1_output(report_path: Path) -> dict:
    """从Q1报告中提取产物数据（v1.4升级：增加市场阶段、宏观概率、假设锚定表）"""
    with open(report_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', str(report_path))
    date_str = date_match.group(1) if date_match else datetime.now().strftime('%Y-%m-%d')
    
    rating = extract_macro_rating(text)
    pos_coef = extract_position_coefficient(text, rating)
    risk_state = extract_risk_state(text)
    sr = extract_support_resistance(text)
    macroscore = extract_macroscore(text)
    market_stage = extract_market_stage(text)
    macro_prob = extract_macro_probability(text)
    assumptions = extract_assumptions(text)
    
    output = _base_output(report_path, date_str)
    output.update({
        'macro_rating': rating,
        'position_coefficient': pos_coef,
        'risk_state': risk_state,
        'macroscore': macroscore,
        'support_resistance': sr,
        'market_stage': market_stage,
        'macro_probability': macro_prob,
        'assumptions': assumptions,
    })
    return output


# ==================== Q2 提取函数 ====================

def extract_q2_output(report_path: Path) -> dict:
    """从Q2报告中提取产物数据"""
    with open(report_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', str(report_path))
    date_str = date_match.group(1) if date_match else datetime.now().strftime('%Y-%m-%d')
    
    # 提取候选板块
    sectors = []
    
    # 方法1：在"候选排序表"或"排序表"区域内搜索（避免匹配到其他表格）
    sort_section = extract_between(text, '候选排序表', '### 6.2')
    if not sort_section:
        sort_section = extract_between(text, '排序表', '策略')
    if sort_section:
        # 匹配 | 1 | 新型显示（面板） | 95 | ... 格式
        sector_rows = re.findall(r'\|\s*\d+\s*\|\s*([^|]+?)\s*\|\s*(\d+)\s*\|', sort_section)
        for name, score in sector_rows:
            name = name.strip()
            if name and name not in ['板块', '综合分', '排序', '板块名'] and len(name) < 25:
                sectors.append({'name': name, 'score': int(score)})
    
    # 方法2：如果排序表没找到，从候选板块深度分析章节提取
    if not sectors:
        for m in re.finditer(r'### (?:候选|重点推荐)\d*[：:]\s*([^\n（(]+)', text):
            name = m.group(1).strip()
            if name and len(name) < 20 and name not in ['深度分析', '持续性评估']:
                sectors.append({'name': name, 'score': 0})
    
    output = _base_output(report_path, date_str)
    output.update({
        'recommended_sectors': sectors[:5],  # 最多5个
        'sector_count': len(sectors),
    })
    return output


# ==================== 交易要素提取（v1.3新增）====================

def _extract_price(text: str, pattern: str) -> float | None:
    """从文本中提取价格"""
    m = re.search(pattern, text)
    if m:
        try:
            val = m.group(1).replace(',', '').strip()
            return float(val)
        except (ValueError, IndexError):
            return None
    return None


def _extract_trading_elements_from_chunk(search_text: str) -> dict:
    """从文本片段中提取量化交易要素（内部函数）"""
    # 提取三级买入价（支持表格格式：保守买入 | 3.80元）
    conservative = _extract_price(search_text, r'保守买入[价]*\s*\|\s*([\d.]+)')
    if conservative is None:
        conservative = _extract_price(search_text, r'保守买入[价]*[\s:：]*([\d.]+)')
    
    neutral = _extract_price(search_text, r'中性买入[价]*\s*\|\s*([\d.]+)')
    if neutral is None:
        neutral = _extract_price(search_text, r'中性买入[价]*[\s:：]*([\d.]+)')
    
    aggressive = _extract_price(search_text, r'激进买入[价]*\s*\|\s*([\d.]+)')
    if aggressive is None:
        aggressive = _extract_price(search_text, r'激进买入[价]*[\s:：]*([\d.]+)')
    
    # 提取止损价（支持表格格式：硬性止损 | 3.72元）
    stop_loss = _extract_price(search_text, r'硬性止损[价]*\s*\|\s*([\d.]+)')
    if stop_loss is None:
        stop_loss = _extract_price(search_text, r'硬性止损[价]*[\s:：]*([\d.]+)')
    
    # 提取目标价（支持表格格式：T1 | 4.83元 或 第一目标位 | 4.83元）
    t1 = _extract_price(search_text, r'T1\s*\|\s*([\d.]+)')
    if t1 is None:
        t1 = _extract_price(search_text, r'第一目标位.*?\|\s*([\d.]+)')
    if t1 is None:
        t1 = _extract_price(search_text, r'第一目标位[（(]T1[)）]?[\s:：]*([\d.]+)')
    
    t2 = _extract_price(search_text, r'T2\s*\|\s*([\d.]+)')
    if t2 is None:
        t2 = _extract_price(search_text, r'第二目标位.*?\|\s*([\d.]+)')
    if t2 is None:
        t2 = _extract_price(search_text, r'第二目标位[（(]T2[)）]?[\s:：]*([\d.]+)')
    
    t3 = _extract_price(search_text, r'T3\s*\|\s*([\d.]+)')
    if t3 is None:
        t3 = _extract_price(search_text, r'第三目标位.*?\|\s*([\d.]+)')
    if t3 is None:
        t3 = _extract_price(search_text, r'第三目标位[（(]T3[)）]?[\s:：]*([\d.]+)')
    
    # 提取赔率（支持多种格式：赔率 = 2.0x / 赔率：2.0 / 赔率 2.0x / 赔率约2.0）
    odds = None
    # 方法1：匹配 "赔率... = X.x" 或 "赔率...X.x"（找到带x/倍的最终赔率值）
    # 使用非贪婪匹配，在"赔率"和"x/倍"之间最多50字符
    m = re.search(r'赔率.{0,50}?([\d.]+)[xX倍]', search_text)
    # 方法2：匹配 "赔率：X.x" 或 "赔率约X.x"
    if not m:
        m = re.search(r'赔率[\s:之约]*([\d.]+)(?:\s*[xX倍]|\s*$|\s*)', search_text)
    if m:
        try:
            val = float(m.group(1))
            # comment placeholder
            if 0.1 <= val <= 100:
                odds = val
        except ValueError:
            pass
    # 提取Upside/Downside
    upside = _extract_price(search_text, r'Upside[\s:：]*[+-]?([\d.]+)')
    downside = _extract_price(search_text, r'Downside[\s:：]*[+-]?([\d.]+)')
    
    # 提取当前价（支持表格格式：当前价 | 4.20元）
    current_price = _extract_price(search_text, r'当前价\s*\|\s*([\d.]+)')
    if current_price is None:
        current_price = _extract_price(search_text, r'当前价[\s:：]*([\d.]+)')
    
    result = {}
    if current_price is not None:
        result['current_price'] = current_price
    if any(x is not None for x in [conservative, neutral, aggressive]):
        result['buy_prices'] = {}
        if conservative is not None:
            result['buy_prices']['conservative'] = conservative
        if neutral is not None:
            result['buy_prices']['neutral'] = neutral
        if aggressive is not None:
            result['buy_prices']['aggressive'] = aggressive
    if stop_loss is not None:
        result['stop_loss'] = stop_loss
    if any(x is not None for x in [t1, t2, t3]):
        result['target_prices'] = {}
        if t1 is not None:
            result['target_prices']['t1'] = t1
        if t2 is not None:
            result['target_prices']['t2'] = t2
        if t3 is not None:
            result['target_prices']['t3'] = t3
    if upside is not None:
        result['upside_pct'] = upside
    if downside is not None:
        result['downside_pct'] = downside
    if odds is not None:
        result['odds'] = odds
    
    return result


def extract_trading_elements(text: str, stock_name: str = None) -> dict:
    """从Q3报告中提取量化交易要素
    
    如果提供了stock_name，尝试在stock_name附近提取该标的的交易要素。
    否则从全文提取第一个匹配的交易要素。
    """
    if stock_name:
        # 找到stock_name所有出现的位置，在其周围搜索交易要素
        # 使用较大范围（5000字符），因为交易要素可能在报告中较后的位置
        best_result = {}
        for m in re.finditer(re.escape(stock_name), text):
            idx = m.start()
            start = max(0, idx - 1000)
            end = min(len(text), idx + 4000)
            chunk = text[start:end]
            chunk_result = _extract_trading_elements_from_chunk(chunk)
            # 选择包含最多字段的结果
            if len(chunk_result) > len(best_result):
                best_result = chunk_result
        return best_result
    
    # 未提供stock_name，搜索全文
    return _extract_trading_elements_from_chunk(text)


def extract_q4_valuation_review(text: str) -> dict:
    """从Q4报告中提取估值复核结论（v1.3新增）"""
    review = {}
    
    # 提取估值差异——从模块八或估值复核表格中提取
    # 尝试匹配估值复核表格行：| 京东方A | 4.80元 | 4.75元 | 1.0% | 一致 |
    valuation_rows = re.findall(
        r'\|\s*([^|]+?)\s*\|\s*([\d.]+)[^\d\|]*\|\s*([\d.]+)[^\d\|]*\|\s*([\d.]+)%?\s*\|\s*(一致|微小差异|显著差异)\s*\|',
        text
    )
    if valuation_rows:
        # 取第一个匹配
        _, q3_price, review_price, diff_pct, conclusion = valuation_rows[0]
        try:
            review['q3_target_price'] = float(q3_price)
            review['q4_target_price'] = float(review_price)
            review['valuation_diff_pct'] = float(diff_pct)
            review['conclusion'] = conclusion
        except ValueError:
            pass
    
    # 如果表格匹配失败，尝试文本格式
    if 'conclusion' not in review:
        diff_section = extract_between(text, '模块八', '---')
        if diff_section:
            diff_matches = re.findall(r'差异率[\s:：]*([\d.]+)', diff_section)
            if diff_matches:
                try:
                    review['valuation_diff_pct'] = float(diff_matches[0])
                except ValueError:
                    pass
            conclusion_match = re.search(r'复核结论[\s:：]*(一致|微小差异|显著差异)', diff_section)
            if conclusion_match:
                review['conclusion'] = conclusion_match.group(1)
    
    # 提取假设破坏检测——从假设表格中提取
    # 匹配格式：| A1 | 面板价格持续上涨 | 中 | 5月价格环比下跌 | 减仓50% |
    assumptions = []
    assumption_rows = re.findall(
        r'\|\s*A?\d+\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|',
        text
    )
    for content, evidence, signal, action in assumption_rows:
        content = content.strip()
        if content and content not in ['假设内容', '假设', '---', '当前证据强度']:
            assumptions.append({
                'assumption': content,
                'evidence_strength': evidence.strip(),
                'break_signal': signal.strip(),
                'action': action.strip(),
            })
    if assumptions:
        review['assumption_breaks'] = assumptions
    
    return review


# ==================== Q3 提取函数 ====================

def extract_q3_output(report_path: Path) -> dict:
    """从Q3报告中提取产物数据
    
    修复历史：v1.2修复了股票代码提取正则（增加表格格式和括号格式）
    """
    with open(report_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', str(report_path))
    date_str = date_match.group(1) if date_match else datetime.now().strftime('%Y-%m-%d')
    
    stocks = []
    seen_codes = set()
    
    # 方法1：匹配表格格式 `| 000725 | 京东方A | 面板 | ...`
    # 筛选包含"通过"、"买入"、"推荐"等关键词的行
    table_rows = re.findall(
        r'\|\s*(\d{6})\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|',
        text
    )
    for code, name, sector, perf, result in table_rows:
        code = code.strip()
        name = name.strip()
        result = result.strip()
        if code in seen_codes:
            continue
        # 只保留明确通过/推荐/买入的行
        if any(k in result for k in ['通过', '买入', '推荐', '候选', '✅', '⭐']):
            seen_codes.add(code)
            stocks.append({
                'code': code,
                'name': name,
                'sector': sector.strip(),
                'recommendation': '买入',
                'track': 'A轨' if 'A轨' in result else 'B轨',
            })
    
    # 方法2：匹配括号格式 `京东方A（000725）` 或 `京东方A(000725)`
    if not stocks:
        bracket_patterns = re.findall(r'([一-龥A-Za-z]+)[（(](\d{6})[)）]', text)
        for name, code in bracket_patterns:
            if code in seen_codes:
                continue
            seen_codes.add(code)
            stocks.append({
                'code': code,
                'name': name,
                'recommendation': '买入',
                'track': 'A轨',
            })
    
    # 方法3：匹配加粗格式 `**000725**`（保留旧逻辑兼容性）
    if not stocks:
        bold_patterns = re.findall(r'\*\*(\d{6})\*\*', text)
        for code in bold_patterns:
            if code in seen_codes:
                continue
            seen_codes.add(code)
            stocks.append({
                'code': code,
                'name': f'标的_{code}',
                'recommendation': '买入',
                'track': 'A轨',
            })
    
    # 治理风险触发判断：检查是否有"F1-F6"且结论是"发现风险"或"触发"
    # 注意：报告中写"快速扫描通过，未发现重大风险信号"→不应触发
    gov_triggered = False
    if 'F1-F6' in text or 'F1-F6评分表' in text:
        # 如果文本中有风险信号相关表述，才触发
        risk_signals = ['治理风险触发', '发现风险信号', '治理折价', '重大治理问题']
        if any(sig in text for sig in risk_signals):
            gov_triggered = True
        # 如果明确写了"未发现风险"或"通过"，则强制不触发
        if '未发现重大风险信号' in text or '快速扫描通过' in text:
            gov_triggered = False
    
    # 为每个stock提取交易要素（v1.3新增）
    for stock in stocks:
        trading = extract_trading_elements(text, stock.get('name', ''))
        if trading:
            stock['trading_elements'] = trading
        
        # v1.4新增：提取估值模型来源和版本
        stock_name = stock.get('name', '')
        stock_code = stock.get('code', '')
        
        # 尝试在stock_name附近提取估值模型信息
        model_source = 'na'
        model_version = None
        gov_discount_applied = False
        gov_discount_rate = None
        macro_adj_applied = False
        macro_adj_factor = None
        
        if stock_name:
            for m in re.finditer(re.escape(stock_name), text):
                idx = m.start()
                start = max(0, idx - 2000)
                end = min(len(text), idx + 4000)
                chunk = text[start:end]
                
                # 估值模型来源
                if '本地估值模型' in chunk or '基于本地估值模型' in chunk:
                    model_source = 'local'
                    mv = re.search(r'v(\d+\.\d+)', chunk)
                    if mv:
                        model_version = mv.group(1)
                elif '新估值模型' in chunk or '三轮推导' in chunk:
                    model_source = 'new_derivation'
                
                # 治理折价
                if '治理折价' in chunk:
                    gov_discount_applied = True
                    gdr = re.search(r'治理折价率\s*[:：]?\s*(\d+)%', chunk)
                    if gdr:
                        gov_discount_rate = int(gdr.group(1)) / 100.0
                
                # 宏观调整
                if '宏观风险调整' in chunk or '宏观调整' in chunk:
                    macro_adj_applied = True
                    maf = re.search(r'宏观风险调整因子\s*[:：]?\s*([+-]?\d+)%', chunk)
                    if maf:
                        macro_adj_factor = int(maf.group(1)) / 100.0
                
                break  # 只用第一次匹配
        
        stock['valuation_model_source'] = model_source
        if model_version:
            stock['model_version'] = model_version
        stock['governance_discount_applied'] = gov_discount_applied
        if gov_discount_rate is not None:
            stock['governance_discount_rate'] = gov_discount_rate
        stock['macro_adjustment_applied'] = macro_adj_applied
        if macro_adj_factor is not None:
            stock['macro_adjustment_factor'] = macro_adj_factor
        
        # v1.4新增：利润预测概要
        stock['profit_forecast'] = {
            'y1_net_profit': None,
            'y1_revenue_drivers': [],
            'formula_completeness': False,
        }
        if stock_name:
            for m in re.finditer(re.escape(stock_name), text):
                idx = m.start()
                start = max(0, idx - 3000)
                end = min(len(text), idx + 5000)
                chunk = text[start:end]
                
                # 检查利润预测算式完整性（v5.2 C.1格式）
                has_drivers = '驱动1' in chunk or '驱动一' in chunk
                has_revenue = '总营收' in chunk
                has_net_profit = '净利润' in chunk
                has_gm_profit = '归母净利润' in chunk
                
                stock['profit_forecast']['formula_completeness'] = (
                    has_drivers and has_revenue and has_net_profit and has_gm_profit
                )
                
                # 提取净利润预测值
                np_match = re.search(r'1年利润预测\s*[=＝]\s*([\d.]+)\s*亿', chunk)
                if np_match:
                    stock['profit_forecast']['y1_net_profit'] = float(np_match.group(1))
                
                break
    
    # 提取Q1假设引用
    q1_assumptions_passed = []
    for m in re.finditer(r'Q1-A\d+', text):
        q1_assumptions_passed.append(m.group())
    q1_assumptions_passed = list(set(q1_assumptions_passed))
    
    output = _base_output(report_path, date_str)
    output.update({
        'recommended_stocks': stocks,
        'governance_risk_triggered': gov_triggered,
        'stock_count': len(stocks),
        'q1_assumptions_passed': q1_assumptions_passed,
    })
    return output


# ==================== Q4 提取函数 ====================

def extract_q4_output(report_path: Path) -> dict:
    """从Q4报告中提取产物数据"""
    with open(report_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', str(report_path))
    date_str = date_match.group(1) if date_match else datetime.now().strftime('%Y-%m-%d')
    
    # 提取审核结论
    # 优先从"最终审核结论"表格中提取整体结论（避免被单个标的的"淘汰"干扰）
    verdict = '有条件通过'
    conclusion_section = extract_between(text, '最终审核结论', '---')
    if conclusion_section:
        if '不通过' in conclusion_section:
            verdict = '不通过'
        elif '全部通过' in conclusion_section or 'PASS' in conclusion_section:
            verdict = '通过'
        elif '有条件通过' in conclusion_section:
            verdict = '有条件通过'
    else:
        # fallback：全文搜索，但要排除Stage 1的单个标的淘汰
        if '整体风险评级' in text and '不通过' in text:
            verdict = '不通过'
        elif '全部通过' in text:
            verdict = '通过'
    
    # 提取被排除的标的
    excluded = []
    for m in re.finditer(r'(?:排除|淘汰)[：:]\s*([^（(]+)[（(](\d{6})[)）]', text):
        excluded.append({'name': m.group(1).strip(), 'code': m.group(2)})
    
    # 提取估值复核结论（v1.3新增）
    valuation_review = extract_q4_valuation_review(text)
    
    # v1.4新增：提取final_recommendations列表
    final_recommendations = []
    # 尝试从"最终推荐"或"审核结论"部分提取
    rec_section = extract_between(text, '最终推荐', '---')
    if not rec_section:
        rec_section = extract_between(text, '审核结论', '---')
    if rec_section:
        # 匹配推荐行：| 中矿资源 | 002738 | 买入 | ...
        rec_rows = re.findall(
            r'\|\s*([^|]+?)\s*\|\s*(\d{6})\s*\|\s*(买入|推荐|通过|条件通过)[^|]*\|',
            rec_section
        )
        for name, code, rec in rec_rows:
            name = name.strip()
            if name and name not in ['标的', '名称', '股票']:
                final_recommendations.append({
                    'name': name,
                    'code': code,
                    'q4_recommendation': rec.strip(),
                })
    
    # v1.4新增：提取审计层级
    audit_tier = 'B级'
    tier_match = re.search(r'审计层级[：:]\s*(A级|B级|C级|D级)', text)
    if tier_match:
        audit_tier = tier_match.group(1)
    else:
        # 从结论推断
        if verdict == '通过':
            audit_tier = 'A级'
        elif verdict == '不通过':
            audit_tier = 'D级'
        elif verdict == '有条件通过':
            audit_tier = 'B级'
    
    # v1.4新增：模型审核结果（简化版，从文本中提取）
    model_audit = {
        'model_exists': '本地估值模型' in text or '估值模型审核' in text,
        'audit_passed': '模型审核通过' in text or '审核通过' in text,
        'corrections_applied': [],
        'direction_stability': 'unknown',
        'out_of_sample_valid': '样本外' in text and '通过' in text,
        'brier_score': None,
    }
    # 提取修正项
    corrections = re.findall(r'修正[：:]\s*([^\n]+)', text)
    model_audit['corrections_applied'] = [c.strip() for c in corrections[:5]]
    # 提取Brier分数
    brier_match = re.search(r'Brier[分数]*[：:]\s*([\d.]+)', text)
    if brier_match:
        model_audit['brier_score'] = float(brier_match.group(1))
    # 方向稳定性
    if '方向稳定' in text:
        model_audit['direction_stability'] = 'stable'
    elif '方向不稳定' in text or '频繁翻转' in text:
        model_audit['direction_stability'] = 'unstable'
    
    # v1.4新增：估值模型更新记录
    valuation_model_updates = []
    vm_section = extract_between(text, '估值模型更新', '---')
    if vm_section:
        vm_rows = re.findall(
            r'\|\s*([^|]+?)\s*\|\s*(\d{6})\s*\|\s*(update|create)\s*\|\s*v?([\d.]+)\s*\|\s*v?([\d.]+)\s*\|',
            vm_section
        )
        for name, code, action, old_v, new_v in vm_rows:
            valuation_model_updates.append({
                'stock': name.strip(),
                'code': code,
                'action': action.strip(),
                'old_version': old_v.strip(),
                'new_version': new_v.strip(),
            })
    
    output = _base_output(report_path, date_str)
    output.update({
        'verdict': verdict,
        'excluded_stocks': excluded,
        'fresh_context_completed': 'Fresh Context' in text or '独立审查' in text,
        'final_recommendations': final_recommendations,
        'audit_tier': audit_tier,
        'model_audit_result': model_audit,
        'lessons_logged': 'lessons' in text or '错误库' in text,
        'valuation_model_updates': valuation_model_updates,
    })
    if valuation_review:
        output['valuation_review'] = valuation_review
    
    return output


# ==================== Q5 提取函数 ====================

def extract_q5_output(report_path: Path) -> dict:
    """从Q5报告中提取产物数据"""
    with open(report_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', str(report_path))
    date_str = date_match.group(1) if date_match else datetime.now().strftime('%Y-%m-%d')
    
    # 提取偏差记录
    deviations = []
    deviation_rows = re.findall(r'\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(P\d)\s*\|\s*([^|]+?)\s*\|', text)
    for item, desc, level, reason in deviation_rows:
        item = item.strip()
        if item and item not in ['偏差项', '项目', '---']:
            deviations.append({
                'item': item,
                'description': desc.strip(),
                'level': level.strip(),
                'reason': reason.strip(),
            })
    
    # v1.4新增：提取估值模型反馈
    valuation_model_feedback = []
    vmf_section = extract_between(text, '估值模型反馈', '---')
    if not vmf_section:
        vmf_section = extract_between(text, '模型偏差', '---')
    if vmf_section:
        vmf_rows = re.findall(
            r'\|\s*([^|]+?)\s*\|\s*(\d{6})\s*\|\s*v?([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([^|]+?)\s*\|',
            vmf_section
        )
        for name, code, model_v, pred_price, actual_price, dev_pct, assessment in vmf_rows:
            valuation_model_feedback.append({
                'stock': name.strip(),
                'code': code,
                'model_version': model_v.strip(),
                'predicted_price': float(pred_price),
                'actual_price_30d': float(actual_price),
                'deviation_pct': float(dev_pct),
                'assessment': assessment.strip(),
            })
    
    output = _base_output(report_path, date_str)
    output.update({
        'deviation_record': deviations,
        'deviation_count': len(deviations),
        'is_first_run': '首日运行' in text or '首次运行' in text,
        'valuation_model_feedback': valuation_model_feedback,
    })
    return output


# ==================== 自动提取 ====================

def find_report(report_dir: Path, stage: str) -> Path | None:
    """在报告目录中查找指定阶段的报告文件"""
    patterns = {
        'Q1': '*指数方向预测*.md',
        'Q2': '*板块分析*.md',
        'Q3': '*个股深度筛选*.md',
        'Q4': '*风险审核*.md',
        'Q5': '*回测验证*.md',
    }
    pattern = patterns.get(stage, '*.md')
    matches = list(report_dir.glob(pattern))
    base_matches = [m for m in matches if not re.search(r'_v\d+\.md$', str(m))]
    if base_matches:
        return base_matches[0]
    return matches[0] if matches else None


def _validate_output(output: dict, stage: str) -> list[str]:
    """验证产物字段是否符合契约要求"""
    required = {
        'Q1': REQUIRED_Q1_FIELDS,
        'Q2': REQUIRED_Q2_FIELDS,
        'Q3': REQUIRED_Q3_FIELDS,
        'Q4': REQUIRED_Q4_FIELDS,
        'Q5': REQUIRED_Q5_FIELDS,
    }.get(stage, [])
    missing = [f for f in required if f not in output]
    return missing


def auto_extract_all(date_str: str, report_base: Path = Path('D:/StockAI/报告')) -> dict:
    """自动提取所有阶段的产物"""
    report_dir = report_base / date_str
    if not report_dir.exists():
        return {'error': f'报告目录不存在: {report_dir}'}
    
    extractors = {
        'Q1': extract_q1_output,
        'Q2': extract_q2_output,
        'Q3': extract_q3_output,
        'Q4': extract_q4_output,
        'Q5': extract_q5_output,
    }
    
    results = {}
    for stage, extractor in extractors.items():
        report = find_report(report_dir, stage)
        if not report:
            results[stage] = {'error': '报告未找到'}
            continue
        
        try:
            output = extractor(report)
            missing = _validate_output(output, stage)
            
            summary_dir = Path('D:/StockAI/data/summary')
            summary_dir.mkdir(parents=True, exist_ok=True)
            output_path = summary_dir / f'{stage.lower()}_output_{date_str}.json'
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(output, f, ensure_ascii=False, indent=2)
            
            # Q5产物写入 data/products/{DATE}/Q5_product.json
            if stage == 'Q5':
                product_dir = Path('D:/StockAI/data/products') / date_str
                product_dir.mkdir(parents=True, exist_ok=True)
                q5_product_path = product_dir / 'Q5_product.json'
                with open(q5_product_path, 'w', encoding='utf-8') as f:
                    json.dump(output, f, ensure_ascii=False, indent=2)
                result['product_path'] = str(q5_product_path).replace('\\', '/')
            
            result = {
                'status': 'ok',
                'path': str(output_path).replace('\\', '/'),
                'fields_count': len(output),
            }
            if missing:
                result['warning'] = f'契约字段缺失: {missing}'
            results[stage] = result
        except Exception as e:
            results[stage] = {'error': str(e), 'traceback': f'{type(e).__name__}: {e}'}
    
    return results


def main():
    parser = argparse.ArgumentParser(description='从报告中提取产物JSON')
    parser.add_argument('--stage', choices=['Q1', 'Q2', 'Q3', 'Q4', 'Q5'], help='阶段')
    parser.add_argument('--report', type=Path, help='报告文件路径')
    parser.add_argument('--output', type=Path, help='输出JSON路径')
    parser.add_argument('--auto', action='store_true', help='自动模式：从报告目录提取所有阶段')
    parser.add_argument('--date', default=datetime.now().strftime('%Y-%m-%d'), help='日期 (YYYY-MM-DD)')
    
    args = parser.parse_args()
    
    if args.auto:
        results = auto_extract_all(args.date)
        print(json.dumps(results, ensure_ascii=False, indent=2))
    elif args.stage and args.report:
        extractors = {
            'Q1': extract_q1_output,
            'Q2': extract_q2_output,
            'Q3': extract_q3_output,
            'Q4': extract_q4_output,
            'Q5': extract_q5_output,
        }
        extractor = extractors.get(args.stage)
        if not extractor:
            print(f'{args.stage}提取功能不存在')
            return
        
        output = extractor(args.report)
        missing = _validate_output(output, args.stage)
        if missing:
            print(f'[WARNING] 契约字段缺失: {missing}')
        
        output_path = args.output or Path(f'data/summary/{args.stage.lower()}_output_{args.date}.json')
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        print(f'产物已保存: {output_path}')
        if missing:
            print(f'[WARNING] 契约字段缺失: {missing}，请检查报告格式')
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
