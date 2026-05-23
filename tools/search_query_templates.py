#!/usr/bin/env python3
"""
搜索查询模板管理器
强制标准化搜索关键词，杜绝"缺少年份过滤"导致返回过时数据。

用法:
    from tools.search_query_templates import build_query, validate_query
    q = build_query("PMI", "2026年4月")
    ok, reason = validate_query(q)
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Optional


SEARCH_TEMPLATES: dict[str, str] = {
    "CPI": "{year}年{month}月 CPI 同比 国家统计局",
    "PPI": "{year}年{month}月 PPI 同比 国家统计局",
    "PMI": "{year}年{month}月 制造业PMI 官方",
    "M2": "{year}年{month}月 M2 同比增速 央行",
    "社融": "{year}年{month}月 社会融资规模 增量 央行",
    "LPR": "{year}年{month}月 LPR 贷款市场报价利率",
    "非农": "{year}年{month}月 非农就业 美国 劳工部",
    "失业率": "{year}年{month}月 城镇调查失业率 国家统计局",
    "上证收盘": "{year}年{month}月{day}日 上证指数 收盘",
    "深证收盘": "{year}年{month}月{day}日 深证成指 收盘",
    "创业板收盘": "{year}年{month}月{day}日 创业板指 收盘",
    "融资余额": "{year}年{month}月{day}日 A股 融资余额",
    "成交额": "{year}年{month}月{day}日 A股 成交额 两市",
    "涨停跌停": "{year}年{month}月{day}日 涨停 跌停 家数",
    "板块涨幅排行": "{year}年{month}月{day}日 板块涨幅 排行 行业",
    "行业资金流向": "{year}年{month}月{day}日 行业资金流向 主力净流入",
}


FORBIDDEN_PATTERNS: list[str] = [
    # 包含"最新""最近"等模糊时间词
    r"最新|最近|上月|前月|去年同期",
    # 宏观指标查询词中完全缺少年份（没有任何4位数字）
    r"^(?!.*\d{4}).*(?:CPI|PPI|制造业PMI|PMI|M2|社融|LPR|非农|失业率)",
    # 仅指标名+数字，没有任何时间限定
    r"^(?:CPI|PPI|PMI|M2|LPR|社融|非农|失业率)\s*[\d\.]+$",
    # 年份为2位数（歧义风险）
    r"\b2\d{1}年|\b[\d]{2}年\d{1,2}月",
]


@dataclass
class ValidationResult:
    safe: bool
    level: str  # "PASS" / "WARN" / "ERROR"
    reason: str


def _parse_date_context(date_context: str) -> dict[str, str]:
    """
    从日期上下文中提取年、月、日。

    支持格式:
        - "2026年4月"
        - "2026-04"
        - "2026/04"
        - "2026年4月30日"
        - "2026-04-30"
    """
    result: dict[str, str] = {"year": "", "month": "", "day": ""}

    # 匹配 2026年4月30日 或 2026年4月
    m = re.search(r"(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})?日?", date_context)
    if m:
        result["year"] = m.group(1)
        result["month"] = m.group(2).zfill(2)
        if m.group(3):
            result["day"] = m.group(3).zfill(2)
        return result

    # 匹配 2026-04-30 或 2026-04
    m = re.search(r"(\d{4})[\-/](\d{1,2})(?:[\-/](\d{1,2}))?", date_context)
    if m:
        result["year"] = m.group(1)
        result["month"] = m.group(2).zfill(2)
        if m.group(3):
            result["day"] = m.group(3).zfill(2)
        return result

    # 匹配纯数字 202604 或 20260430
    m = re.search(r"(\d{4})(\d{2})(\d{2})?\b", date_context)
    if m:
        result["year"] = m.group(1)
        result["month"] = m.group(2).zfill(2)
        if m.group(3):
            result["day"] = m.group(3).zfill(2)
        return result

    raise ValueError(f"无法解析日期上下文: {date_context}")


def build_query(
    indicator: str,
    date_context: str,
    day: Optional[str] = None,
) -> str:
    """
    根据指标和日期上下文生成安全的搜索关键词。

    Args:
        indicator: 指标名称，需在 SEARCH_TEMPLATES 中存在
        date_context: 日期上下文，如 "2026年4月"、"2026-04"
        day: 可选的日期，用于日级指标；若 date_context 已含日则忽略

    Returns:
        格式化后的搜索关键词

    Raises:
        ValueError: 指标不在模板中，或日期上下文格式异常
    """
    if indicator not in SEARCH_TEMPLATES:
        available = ", ".join(SEARCH_TEMPLATES.keys())
        raise ValueError(
            f"未知指标 '{indicator}'。可用指标: {available}"
        )

    parsed = _parse_date_context(date_context)
    if day and not parsed["day"]:
        parsed["day"] = day.zfill(2)

    template = SEARCH_TEMPLATES[indicator]
    # 如果模板需要 day 但未提供，使用占位符或兜底
    if "{day}" in template and not parsed["day"]:
        parsed["day"] = "01"

    return template.format(**parsed)


def validate_query(query: str) -> ValidationResult:
    """
    检查搜索词是否安全（不含模糊词汇、含年份限定）。

    校验规则:
        1. 查询字符串不能为空
        2. 不得包含 FORBIDDEN_PATTERNS 中的模糊词汇
        3. 必须包含4位年份数字（如2026）
        4. 宏观指标类查询必须包含明确的月份限定

    Args:
        query: 搜索关键词

    Returns:
        ValidationResult，包含安全状态、级别和原因
    """
    if not query or not query.strip():
        return ValidationResult(
            safe=False, level="ERROR", reason="查询字符串为空"
        )

    query_stripped = query.strip()

    # 规则1: 检查禁止模式
    for pattern in FORBIDDEN_PATTERNS:
        if re.search(pattern, query_stripped, flags=re.IGNORECASE):
            return ValidationResult(
                safe=False,
                level="ERROR",
                reason=f"命中禁止模式: 包含模糊或缺少年份的表达式 (pattern={pattern})",
            )

    # 规则2: 必须包含4位年份
    if not re.search(r"\d{4}年|\d{4}[\-/]", query_stripped):
        return ValidationResult(
            safe=False,
            level="ERROR",
            reason="查询词缺少4位年份限定，可能导致返回过时数据",
        )

    # 规则3: 宏观指标必须包含月份
    macro_keywords = ["CPI", "PPI", "PMI", "M2", "社融", "LPR", "非农", "失业率"]
    if any(kw in query_stripped for kw in macro_keywords):
        if not re.search(r"\d{1,2}月", query_stripped):
            return ValidationResult(
                safe=False,
                level="WARN",
                reason="宏观指标查询缺少月份限定",
            )

    return ValidationResult(
        safe=True, level="PASS", reason="查询词通过安全检查"
    )


if __name__ == "__main__":
    # 简单测试用例
    test_cases = [
        ("PMI", "2026年4月", None),
        ("CPI", "2026-04", None),
        ("上证收盘", "2026年4月", "30"),
        ("成交额", "2026/04/30", None),
        ("LPR", "202604", None),
    ]

    print("=" * 60)
    print("搜索查询模板管理器 - 快速测试")
    print("=" * 60)

    for indicator, date_ctx, day in test_cases:
        q = build_query(indicator, date_ctx, day)
        v = validate_query(q)
        status = "[PASS]" if v.safe else "[FAIL]"
        print(f"\n{status} 指标: {indicator} | 日期: {date_ctx}")
        print(f"   生成查询: {q}")
        print(f"   校验结果: [{v.level}] {v.reason}")

    # 测试危险查询
    dangerous_queries = [
        "PMI 49.0",  # 无年份
        "最新 CPI 同比",  # 模糊时间
        "4月制造业PMI",  # 缺少年份
    ]
    print("\n" + "=" * 60)
    print("危险查询拦截测试")
    print("=" * 60)
    for dq in dangerous_queries:
        v = validate_query(dq)
        status = "[PASS]" if v.safe else "[BLOCKED]"
        print(f"\n{status} 查询: {dq}")
        print(f"   原因: [{v.level}] {v.reason}")
