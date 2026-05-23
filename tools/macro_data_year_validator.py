#!/usr/bin/env python3
"""
宏观数据年份校验器
自动校验宏观指标的年份和发布日期是否合理，防止误用过时数据。

用法:
    from tools.macro_data_year_validator import validate_indicator, scan_report_for_macro_data
    result = validate_indicator("PMI", "2026-04-30", 50.3, previous_value=50.5)
    print(result.reason)
"""
from __future__ import annotations
import re
import calendar
from datetime import date, datetime
from dataclasses import dataclass
from typing import Optional, Union


@dataclass
class ValidationResult:
    passed: bool
    level: str  # "PASS" / "WARN" / "ERROR"
    reason: str


# ---------------------------------------------------------------------------
# 发布日期规律定义
#   key: 指标名称（需与 MACRO_INDICATORS 的 key 前缀保持一致）
#   value: 描述信息，供人工参考；程序中按类型处理
# ---------------------------------------------------------------------------
KNOWN_RELEASE_DATES: dict[str, dict[str, Union[str, int]]] = {
    "CPI": {"type": "around_day", "day": 10, "tolerance": 2, "desc": "每月10日左右"},
    "PPI": {"type": "around_day", "day": 10, "tolerance": 2, "desc": "每月10日左右"},
    "PMI": {"type": "last_day", "desc": "每月最后一天"},
    "M2": {"type": "range", "start": 10, "end": 15, "desc": "每月10-15日"},
    "社融": {"type": "range", "start": 10, "end": 15, "desc": "每月10-15日"},
    "LPR": {"type": "around_day", "day": 20, "tolerance": 1, "desc": "每月20日（遇节假日顺延）"},
    "非农": {"type": "first_friday", "desc": "每月第一个周五"},
    "失业率": {"type": "around_day", "day": 15, "tolerance": 2, "desc": "每月15日左右"},
}


# ---------------------------------------------------------------------------
# 最新已知宏观数据基准（作为合理性校验的锚点）
# 格式: "指标名": { (year, month): value }
# ---------------------------------------------------------------------------
MACRO_INDICATORS: dict[str, dict[tuple[int, int], float]] = {
    "PMI": {
        (2026, 4): 50.3,
    },
    "CPI": {
        (2026, 4): 1.2,
    },
    "PPI": {
        (2026, 4): -1.4,
    },
    "M2": {
        (2026, 4): 8.0,
    },
    "社融": {
        (2026, 4): 1.15,  # 万亿元，仅示例
    },
    "失业率": {
        (2026, 4): 5.1,
    },
    "LPR_1Y": {
        (2026, 4): 3.10,
    },
    "LPR_5Y": {
        (2026, 4): 3.60,
    },
}


# 允许的单月环比/同比变化幅度阈值（绝对值）
CHANGE_THRESHOLDS: dict[str, float] = {
    "PMI": 1.5,
    "CPI": 0.5,
    "PPI": 0.8,
    "M2": 0.5,
    "社融": 0.5,  # 万亿元级别
    "失业率": 0.3,
    "LPR_1Y": 0.25,
    "LPR_5Y": 0.25,
    "LPR": 0.25,
    "非农": 15.0,  # 万人级别
}


# ---------------------------------------------------------------------------
# 辅助函数
# ---------------------------------------------------------------------------
def _resolve_indicator_key(name: str) -> Optional[str]:
    """
    将各种指标名称变体归一化为 MACRO_INDICATORS / KNOWN_RELEASE_DATES 的 key。
    """
    name_norm = name.upper().replace("制造业", "").replace("城镇调查", "")
    mapping: dict[str, str] = {
        "PMI": "PMI",
        "CPI": "CPI",
        "PPI": "PPI",
        "M2": "M2",
        "社融": "社融",
        "社会融资规模": "社融",
        "失业率": "失业率",
        "LPR": "LPR",
        "LPR_1Y": "LPR_1Y",
        "LPR_5Y": "LPR_5Y",
        "一年期LPR": "LPR_1Y",
        "五年期LPR": "LPR_5Y",
        "非农": "非农",
        "非农就业": "非农",
    }
    for k, v in mapping.items():
        if k in name_norm:
            return v
    return None


def _default_release_date(indicator_key: str, year: int, month: int) -> date:
    """
    根据指标发布规律，返回该月最可能的发布日期。
    当报告文本仅提供年月时，用此函数推断一个合理的发布日进行校验。
    """
    rule = KNOWN_RELEASE_DATES.get(indicator_key)
    if not rule:
        return date(year, month, 1)
    rtype = rule.get("type")
    if rtype == "last_day":
        return date(year, month, calendar.monthrange(year, month)[1])
    elif rtype == "around_day":
        return date(year, month, rule["day"])
    elif rtype == "range":
        return date(year, month, rule["start"])
    elif rtype == "first_friday":
        first_weekday, _ = calendar.monthrange(year, month)
        first_friday = 1 + (4 - first_weekday) % 7
        return date(year, month, first_friday)
    return date(year, month, 1)


def _parse_date_input(
    reported_date: Union[str, date, datetime],
) -> Optional[date]:
    """
    将输入的日期字符串或 date 对象统一转为 date 对象。
    支持的字符串格式:
        - 2026-04-30
        - 2026年4月30日
        - 2026/04/30
        - 2026-04（缺省取该月1日）
    """
    if isinstance(reported_date, datetime):
        return reported_date.date()
    if isinstance(reported_date, date):
        return reported_date

    # 尝试多种格式
    patterns = [
        r"(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日",
        r"(\d{4})[\-/](\d{1,2})[\-/](\d{1,2})",
        r"(\d{4})年\s*(\d{1,2})月",
        r"(\d{4})[\-/](\d{1,2})",
    ]
    for pat in patterns:
        m = re.search(pat, reported_date)
        if m:
            y, mo = int(m.group(1)), int(m.group(2))
            d = int(m.group(3)) if m.lastindex and m.lastindex >= 3 else 1
            try:
                return date(y, mo, d)
            except ValueError:
                return None
    return None


def _check_release_date(indicator_key: str, d: date) -> Optional[str]:
    """
    检查发布日期是否符合已知规律。
    返回错误描述字符串；若通过则返回 None。
    """
    rule = KNOWN_RELEASE_DATES.get(indicator_key)
    if not rule:
        return None  # 未知指标不做发布日校验

    rtype = rule.get("type")
    if rtype == "around_day":
        target = rule["day"]
        tol = rule["tolerance"]
        if not (target - tol <= d.day <= target + tol):
            return (
                f"{indicator_key} 通常在每月{target}日左右发布（允许±{tol}天），"
                f"但给定日期为 {d.day} 日"
            )
    elif rtype == "last_day":
        last = calendar.monthrange(d.year, d.month)[1]
        if d.day != last:
            return (
                f"{indicator_key} 通常在每月最后一天发布，"
                f"但给定日期为 {d.day} 日（该月最后一日为 {last} 日）"
            )
    elif rtype == "range":
        start = rule["start"]
        end = rule["end"]
        if not (start <= d.day <= end):
            return (
                f"{indicator_key} 通常在每月{start}-{end}日发布，"
                f"但给定日期为 {d.day} 日"
            )
    elif rtype == "first_friday":
        # 计算该月第一个周五
        first_weekday, _ = calendar.monthrange(d.year, d.month)
        # first_weekday: Monday=0
        # 第一个周五的日期 = 1 + (4 - first_weekday) % 7
        first_friday = 1 + (4 - first_weekday) % 7
        if d.day != first_friday:
            return (
                f"{indicator_key} 通常在每月第一个周五发布，"
                f"该月第一个周五为 {first_friday} 日，但给定日期为 {d.day} 日"
            )
    return None


def _check_year_reasonable(d: date, current_year: int = 2026) -> Optional[str]:
    """
    检查年份是否为当前年份或合理滞后年份。
    宏观数据通常引用最近一期，非当前年份数据需明确标注为历史对比。
    """
    if d.year > current_year:
        return f"年份 {d.year} 大于当前年份 {current_year}，疑似未来数据"
    if d.year < current_year:
        return (
            f"年份 {d.year} 不是当前年份 {current_year}，"
            f"请确认是否为历史对比数据，否则可能误用过时数据"
        )
    return None


def _check_value_change(
    indicator_key: str,
    value: float,
    previous_value: Optional[float],
) -> Optional[str]:
    """
    检查前值到现值的变化幅度是否异常。
    返回警告描述；若无异常返回 None。
    """
    if previous_value is None:
        return None

    threshold = CHANGE_THRESHOLDS.get(indicator_key)
    if threshold is None:
        return None

    change = abs(value - previous_value)
    if change > threshold:
        return (
            f"{indicator_key} 从前值 {previous_value} 变为 {value}，"
            f"变化幅度 {change:.2f}，超过阈值 {threshold}"
        )
    return None


# ---------------------------------------------------------------------------
# 主校验函数
# ---------------------------------------------------------------------------
def validate_indicator(
    name: str,
    reported_date: Union[str, date, datetime],
    reported_value: float,
    previous_value: Optional[float] = None,
    current_year: int = 2026,
) -> ValidationResult:
    """
    校验单个宏观指标的数据是否合理。

    校验维度:
        1. 发布日期是否符合已知规律（如 PMI 不会在每月 5 日发布）
        2. 年份是否为当前年份或合理滞后年份
        3. 前值到现值的变化幅度是否异常（如 PMI 从 50.5 跳到 49.0，变化 -1.5pct 需告警）

    Args:
        name: 指标名称，如 "制造业PMI"、"CPI"、"M2"
        reported_date: 报告声称的发布日期（字符串或 date/datetime）
        reported_value: 报告中的指标数值
        previous_value: 可选的上期数值，用于变化幅度校验
        current_year: 当前年份，默认 2026

    Returns:
        ValidationResult，包含通过状态、级别和详细原因
    """
    indicator_key = _resolve_indicator_key(name)
    if indicator_key is None:
        return ValidationResult(
            passed=False,
            level="ERROR",
            reason=f"未知指标 '{name}'，无法进行校验",
        )

    # 解析日期
    d = _parse_date_input(reported_date)
    if d is None:
        return ValidationResult(
            passed=False,
            level="ERROR",
            reason=f"无法解析日期: {reported_date}",
        )

    errors: list[str] = []
    warns: list[str] = []

    # 1. 发布日期校验
    release_err = _check_release_date(indicator_key, d)
    if release_err:
        errors.append(release_err)

    # 2. 年份合理性
    year_err = _check_year_reasonable(d, current_year)
    if year_err:
        warns.append(year_err)

    # 3. 变化幅度
    change_warn = _check_value_change(indicator_key, reported_value, previous_value)
    if change_warn:
        warns.append(change_warn)

    # 4. 与已知基准比对（仅当基准存在时）
    base_map = MACRO_INDICATORS.get(indicator_key)
    if base_map:
        base_value = base_map.get((d.year, d.month))
        if base_value is not None:
            if abs(reported_value - base_value) > 0.05:
                warns.append(
                    f"{indicator_key}({d.year}年{d.month}月) 报告值 {reported_value} "
                    f"与已知基准 {base_value} 不一致，偏差 {abs(reported_value - base_value):.2f}"
                )

    if errors:
        return ValidationResult(
            passed=False,
            level="ERROR",
            reason="; ".join(errors + warns),
        )
    if warns:
        return ValidationResult(
            passed=True,
            level="WARN",
            reason="; ".join(warns),
        )
    return ValidationResult(
        passed=True,
        level="PASS",
        reason="所有校验项通过",
    )


# ---------------------------------------------------------------------------
# 报告扫描函数
# ---------------------------------------------------------------------------
def scan_report_for_macro_data(
    report_text: str,
    current_year: int = 2026,
) -> list[ValidationResult]:
    """
    从报告文本中提取引用的宏观指标并逐一校验。

    支持的引用格式（尽量覆盖常见写法）:
        - "2026年4月制造业PMI为50.3%"
        - "2026年4月PMI 50.3"
        - "4月制造业PMI：50.3%（2026年）"
        - "CPI同比1.2%（2026年4月）"
        - "2026-04-30，CPI同比 1.2%"
        - "M2同比增速8.0%（2026年4月）"

    Args:
        report_text: 报告全文
        current_year: 当前年份

    Returns:
        每条匹配记录的校验结果列表
    """
    results: list[ValidationResult] = []

    # 模式A: 带年份前缀 "2026年4月制造业PMI为50.3%"
    pattern_a = re.compile(
        r"(\d{4})年\s*(\d{1,2})月\s*(?:制造业)?(CPI|PPI|PMI|M2|社融|LPR|非农|失业率)\D*?(\d+\.?\d*)"
    )
    for m in pattern_a.finditer(report_text):
        year, month, name, val = m.group(1), m.group(2), m.group(3), m.group(4)
        ind_key = _resolve_indicator_key(name) or name
        default_d = _default_release_date(ind_key, int(year), int(month))
        r = validate_indicator(
            name,
            default_d,
            float(val),
            current_year=current_year,
        )
        results.append(r)

    # 模式B: 日期+指标 "2026-04-30 CPI同比 1.2%"
    pattern_b = re.compile(
        r"(\d{4}[\-/]\d{1,2}[\-/]\d{1,2})\D{0,10}(CPI|PPI|PMI|M2|社融|LPR|非农|失业率)\D*?(\d+\.?\d*)"
    )
    for m in pattern_b.finditer(report_text):
        date_str, name, val = m.group(1), m.group(2), m.group(3)
        r = validate_indicator(
            name,
            date_str,
            float(val),
            current_year=current_year,
        )
        # 去重：如果与 pattern_a 的结果在指标+月份+数值上完全一致则跳过
        # 简单处理：直接加入
        results.append(r)

    # 模式C: 指标+数值+括号日期 "CPI同比1.2%（2026年4月）"
    pattern_c = re.compile(
        r"(?:制造业)?(CPI|PPI|PMI|M2|社融|LPR|非农|失业率)[^\d]{0,10}(\d+\.?\d*)[^（(]{0,10}[（(](\d{4})年\s*(\d{1,2})月[）)]"
    )
    for m in pattern_c.finditer(report_text):
        name, val, year, month = m.group(1), m.group(2), m.group(3), m.group(4)
        ind_key = _resolve_indicator_key(name) or name
        default_d = _default_release_date(ind_key, int(year), int(month))
        r = validate_indicator(
            name,
            default_d,
            float(val),
            current_year=current_year,
        )
        results.append(r)

    return results


if __name__ == "__main__":
    print("=" * 60)
    print("宏观数据年份校验器 - 快速测试")
    print("=" * 60)

    # 测试1: 正常 PMI
    r = validate_indicator("PMI", "2026-04-30", 50.3, previous_value=50.5)
    print(f"\n1. PMI 正常案例: [{r.level}] {r.reason}")

    # 测试2: PMI 发布日期错误（月中）
    r = validate_indicator("PMI", "2026-04-15", 50.3)
    print(f"2. PMI 日期错误: [{r.level}] {r.reason}")

    # 测试3: 年份错误（2025年被当作2026年）
    r = validate_indicator("PMI", "2025-04-30", 49.0, current_year=2026)
    print(f"3. PMI 年份滞后: [{r.level}] {r.reason}")

    # 测试4: 数值跳变
    r = validate_indicator("CPI", "2026-04-10", 1.2, previous_value=0.5)
    print(f"4. CPI 正常变化: [{r.level}] {r.reason}")

    r = validate_indicator("CPI", "2026-04-10", 3.5, previous_value=0.5)
    print(f"5. CPI 异常跳变: [{r.level}] {r.reason}")

    # 测试5: 报告扫描
    sample_report = """
    2026年4月制造业PMI为50.3%，前值为50.5%。
    CPI同比1.2%（2026年4月），前值0.8%。
    但搜索引擎错误地使用了2025年4月PMI 49.0%的数据。
    2026-04-10 M2同比增速8.0%。
    """
    print("\n" + "=" * 60)
    print("报告扫描测试")
    print("=" * 60)
    scan_results = scan_report_for_macro_data(sample_report, current_year=2026)
    for idx, sr in enumerate(scan_results, 1):
        icon = "[PASS]" if sr.level == "PASS" else "[WARN]" if sr.level == "WARN" else "[ERR]"
        print(f"{idx}. {icon} [{sr.level}] {sr.reason}")
