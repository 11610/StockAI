#!/usr/bin/env python3
"""
Product Bidirectional Verifier — 确保报告正文、JSON产物、总结文件三者关键数值完全一致。

用法:
    python tools/product_bidirectional_verifier.py --report 报告.md --json data.json --stage Q1
    python tools/product_bidirectional_verifier.py --report 报告.md --json data.json
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Optional


@dataclass
class NumericDiff:
    """单个数值差异记录。"""
    field_path: str
    json_value: Any
    report_value: Any
    tolerance: float
    deviation: float
    direction: str  # "json_only", "report_only", "mismatch"
    message: str


@dataclass
class VerifyResult:
    """单次校验结果。"""
    stage: str
    report_path: str
    json_path: str
    passed: bool
    diffs: list[NumericDiff] = field(default_factory=list)
    json_numeric_count: int = 0
    report_numeric_count: int = 0
    matched_count: int = 0


def _flatten_json(obj: Any, prefix: str = "") -> dict[str, Any]:
    """递归扁平化 JSON 对象，返回 {path: value} 字典。"""
    items: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            new_key = f"{prefix}.{k}" if prefix else k
            items.update(_flatten_json(v, new_key))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            new_key = f"{prefix}[{i}]"
            items.update(_flatten_json(v, new_key))
    else:
        items[prefix] = obj
    return items


def _is_numeric(val: Any) -> bool:
    """判断值是否为可比较的数值类型（int/float，且非bool）。"""
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _to_float(val: Any) -> Optional[float]:
    """将值安全转为 float，失败返回 None。"""
    try:
        return float(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _classify_field(field_path: str, stage: str) -> str:
    """根据字段路径和阶段判断数值类型，决定容差规则。"""
    field_lower = field_path.lower()
    if "probability" in field_lower or "prob" in field_lower:
        return "probability"
    if any(x in field_lower for x in ("price", "target", "stop_loss", "buy_price", "止损", "目标价")):
        return "price"
    if any(x in field_lower for x in ("upside", "downside", "percent", "pct", "涨幅", "margin")):
        return "percentage"
    if any(x in field_lower for x in ("coefficient", "position", "limit", "仓位", "系数")):
        return "coefficient"
    if stage == "Q1" and field_path in ("position_coefficient", "macroscore"):
        return "coefficient"
    if stage == "Q2" and "score" in field_lower:
        return "score"
    if stage == "Q3" and "upside" in field_lower:
        return "percentage"
    return "generic"


def _get_tolerance(field_type: str) -> float:
    """根据字段类型返回容差。"""
    rules = {
        "probability": 0.01,
        "price": 0.01,
        "percentage": 0.1,  # 百分比偏差 > 0.1%
        "coefficient": 0.01,
        "score": 0.01,
        "generic": 0.01,
    }
    return rules.get(field_type, 0.01)


def _normalize_percentage(val: float) -> float:
    """将百分比统一为绝对数值（如 11.5% -> 0.115，但 11.5 也视为 11.5%）。

    由于 JSON 中 upside 可能是 -11.5（表示 -11.5%），
    而报告中可能写 -11.5% 或 -0.115，这里统一按原始值比较，
    但在报告中提取时会尝试解析 % 后缀。
    """
    return val


def _extract_report_numerics(report_text: str, stage: str) -> dict[str, list[float]]:
    """从报告正文中提取带上下文标签的关键数值。

    返回 {context_label: [values]}，用于反向比对。
    """
    numerics: dict[str, list[float]] = {}

    # 通用数值提取：先收集所有数值
    all_numbers: list[float] = []

    # 匹配整数/小数（包括负号）
    number_pattern = re.compile(r"-?\d+\.?\d*")
    for m in number_pattern.finditer(report_text):
        num_str = m.group()
        # 排除年份、日期等纯整数
        if "." not in num_str and len(num_str) >= 4 and num_str.startswith(("20", "19")):
            continue
        val = _to_float(num_str)
        if val is not None:
            all_numbers.append(val)

    numerics["__all_numbers__"] = all_numbers

    # 阶段特定模式提取
    patterns: dict[str, list[tuple[str, re.Pattern[str]]]] = {
        "Q1": [
            ("position_coefficient", re.compile(r"仓位系数[:：]\s*([0-9.]+)")),
            ("macroscore", re.compile(r"MacroScore[=:]\s*([\-0-9.]+)(?!\s*因子)")),
            ("up_1m", re.compile(r"1个月.*?(?:概率|prob).*?([0-9.]+)")),
            ("up_3m", re.compile(r"3个月.*?(?:概率|prob).*?([0-9.]+)")),
            ("up_6m", re.compile(r"6个月.*?(?:概率|prob).*?([0-9.]+)")),
        ],
        "Q2": [
            ("top_sector_score", re.compile(r"综合分[:：]?\s*(\d+)")),
            ("position_coefficient", re.compile(r"仓位系数[:：]\s*([0-9.]+)")),
        ],
        "Q3": [
            ("target_price", re.compile(r"目标价[:：]?\s*(?:[^\d]*?)?([0-9.]+)")),
            ("stop_loss", re.compile(r"止损价[:：]?\s*(?:[^\d]*?)?([0-9.]+)")),
            ("upside", re.compile(r"(?:Upside|upside|上涨空间)[:：]?\s*([\-0-9.]+)")),
        ],
        "Q4": [
            ("audit_passed", re.compile(r"(?:审核通过|audit.passed|通过)[:：]?\s*(\d+|true|false|是|否)")),
        ],
        "Q5": [
            ("final_decision", re.compile(r"(?:最终决策|final.decision)[:：]?\s*(\S+)")),
        ],
    }

    stage_patterns = patterns.get(stage, [])
    for label, pattern in stage_patterns:
        for m in pattern.finditer(report_text):
            raw = m.group(1)
            val = _to_float(raw)
            if val is not None:
                numerics.setdefault(label, []).append(val)

    # 提取表格中的关键数值（只匹配与核心字段相关的上下文）
    key_contexts = [
        "仓位", "系数", "概率", "目标价", "止损价", "买入价", "rating",
        "position", "coefficient", "probability", "target", "stop", "buy",
    ]
    table_number_pattern = re.compile(r"\|\s*([^|]+?)\s*\|\s*([0-9.]+)\s*\|")
    for m in table_number_pattern.finditer(report_text):
        ctx = m.group(1).strip()
        raw = m.group(2)
        val = _to_float(raw)
        if val is not None:
            # 只保留包含关键上下文的表格行
            ctx_lower = ctx.lower()
            if any(k in ctx_lower for k in key_contexts):
                key = f"table_{ctx}"
                numerics.setdefault(key, []).append(val)

    return numerics


def _get_stage_key_fields(stage: str) -> list[str]:
    """获取指定阶段必须覆盖的关键字段路径（基于题目要求）。"""
    fields = {
        "Q1": [
            "macro_rating",
            "position_coefficient",
            "macro_probability.up_1m",
            "macro_probability.up_3m",
            "macro_probability.up_6m",
            "market_stage",
        ],
        "Q2": [
            "top_sector.score",
            "top_sector.name",
            "macro_link.position_coefficient",
        ],
        "Q3": [
            "valuation.target_price",
            "valuation.upside",
            "recommendation.rating",
        ],
        "Q4": [
            "audit_tier",
            "model_audit_result.audit_passed",
        ],
        "Q5": [
            "backtest_result.final_decision",
        ],
    }
    return fields.get(stage, [])


def _resolve_json_value(data: dict[str, Any], path: str) -> Any:
    """按点分隔路径从字典中取值，支持嵌套和备选键。"""
    parts = path.split(".")
    current: Any = data
    for part in parts:
        if isinstance(current, dict):
            if part in current:
                current = current[part]
            else:
                # 尝试备选键
                return None
        else:
            return None
    return current


def _resolve_json_value_with_fallbacks(data: dict[str, Any], path: str, stage: str) -> Any:
    """按路径取值，如果失败则尝试常见备选路径。"""
    val = _resolve_json_value(data, path)
    if val is not None:
        return val

    # 备选映射
    fallbacks: dict[str, list[str]] = {
        "Q1.position_coefficient": ["position_coefficient"],
        "Q1.macro_probability.up_1m": ["macro_probability.up_1m", "macro_probability.up_1m"],
        "Q2.top_sector.score": ["top_sector.score", "top_sector.tier"],
        "Q2.macro_link.position_coefficient": ["macro_link.position_coefficient", "position_coefficient"],
        "Q3.valuation.target_price": ["valuation.target_price", "recommended_stocks[0].trading_elements.target_prices.t1"],
        "Q3.valuation.upside": ["valuation.upside"],
        "Q3.recommendation.rating": ["recommendation.rating", "recommendation", "recommended_stocks[0].recommendation"],
        "Q4.audit_tier": ["verdict", "audit_tier"],
        "Q4.model_audit_result.audit_passed": ["fresh_context_completed", "model_audit_result.audit_passed"],
        "Q5.backtest_result.final_decision": ["backtest_result.final_decision"],
    }

    key = f"{stage}.{path}"
    for alt in fallbacks.get(key, []):
        val = _resolve_json_value(data, alt)
        if val is not None:
            return val
    return None


class BidirectionalVerifier:
    """双向校验器：确保 JSON 产物与报告正文的关键数值完全一致。"""

    def __init__(self) -> None:
        self.diffs: list[NumericDiff] = []

    def verify(self, report_path: str | Path, json_path: str | Path, stage: Optional[str] = None) -> dict[str, Any]:
        """执行双向校验。

        Args:
            report_path: 报告文件路径（Markdown）。
            json_path: JSON 产物路径。
            stage: 阶段标识 Q1~Q5；若未提供，自动从文件名推断。

        Returns:
            包含校验结果的字典。
        """
        report_path = Path(report_path)
        json_path = Path(json_path)

        if stage is None:
            stage = self._infer_stage(str(report_path), str(json_path))

        # 读取文件
        with open(json_path, "r", encoding="utf-8") as f:
            json_data = json.load(f)
        with open(report_path, "r", encoding="utf-8") as f:
            report_text = f.read()

        self.diffs = []

        # 1. 从 JSON 提取关键数值
        json_values = self._extract_json_key_values(json_data, stage)

        # 2. 从报告提取关键数值
        report_numerics = _extract_report_numerics(report_text, stage)
        report_all_numbers = report_numerics.get("__all_numbers__", [])

        # 3. 正向比对：JSON -> 报告
        matched_report_indices: set[int] = set()
        for field_path, jval in json_values.items():
            if not _is_numeric(jval):
                # 非数值字段（如字符串），检查文本存在性
                if isinstance(jval, str):
                    if jval not in report_text:
                        self.diffs.append(NumericDiff(
                            field_path=field_path,
                            json_value=jval,
                            report_value=None,
                            tolerance=0,
                            deviation=0,
                            direction="json_only",
                            message=f"字符串值 '{jval}' 在报告中未找到",
                        ))
                continue

            jfloat = float(jval)
            field_type = _classify_field(field_path, stage)
            tolerance = _get_tolerance(field_type)

            # 在报告所有数值中搜索匹配
            found = False
            best_idx = -1
            best_dev = float("inf")
            for idx, rval in enumerate(report_all_numbers):
                if idx in matched_report_indices:
                    continue
                # 百分比字段特殊处理：报告中的数值可能是百分比形式
                compare_rval = rval
                if field_type == "percentage" and abs(rval) < 1.0 and abs(jfloat) > 1.0:
                    # 报告可能是 0.115，JSON是 11.5
                    compare_rval = rval * 100
                elif field_type == "percentage" and abs(rval) > 1.0 and abs(jfloat) < 1.0:
                    # 报告可能是 11.5，JSON是 0.115
                    compare_rval = rval / 100

                dev = abs(jfloat - compare_rval)
                if dev <= tolerance:
                    found = True
                    if dev < best_dev:
                        best_dev = dev
                        best_idx = idx

            if found and best_idx >= 0:
                matched_report_indices.add(best_idx)
            else:
                # 未找到匹配，尝试从带标签的报告中查找
                label_match = False
                for label, vals in report_numerics.items():
                    if label.startswith("__"):
                        continue
                    if field_path.lower().replace(".", "_") in label.lower() or label.lower() in field_path.lower().replace(".", "_"):
                        for rv in vals:
                            dev = abs(jfloat - rv)
                            if dev <= tolerance:
                                label_match = True
                                break
                    if label_match:
                        break

                if not label_match:
                    self.diffs.append(NumericDiff(
                        field_path=field_path,
                        json_value=jfloat,
                        report_value=None,
                        tolerance=tolerance,
                        deviation=best_dev if best_dev != float("inf") else float("inf"),
                        direction="json_only",
                        message=f"JSON 值 {jfloat} 在报告中未找到匹配（容差 {tolerance}）",
                    ))

        # 4. 反向比对：报告 -> JSON
        # 对报告中通过特定模式提取的数值，检查 JSON 中是否有对应
        for label, vals in report_numerics.items():
            if label.startswith("__"):
                continue
            for rval in vals:
                found_in_json = False
                for field_path, jval in json_values.items():
                    if not _is_numeric(jval):
                        continue
                    jfloat = float(jval)
                    field_type = _classify_field(field_path, stage)
                    tolerance = _get_tolerance(field_type)
                    dev = abs(jfloat - rval)
                    if dev <= tolerance:
                        found_in_json = True
                        break
                if not found_in_json:
                    self.diffs.append(NumericDiff(
                        field_path=f"report.{label}",
                        json_value=None,
                        report_value=rval,
                        tolerance=_get_tolerance(_classify_field(label, stage)),
                        deviation=0,
                        direction="report_only",
                        message=f"报告中的数值 {rval}（上下文: {label}）在 JSON 中未找到匹配",
                    ))

        result = VerifyResult(
            stage=stage,
            report_path=str(report_path),
            json_path=str(json_path),
            passed=len(self.diffs) == 0,
            diffs=self.diffs,
            json_numeric_count=len([v for v in json_values.values() if _is_numeric(v)]),
            report_numeric_count=len(report_all_numbers),
            matched_count=len(matched_report_indices),
        )

        return self._result_to_dict(result)

    def _infer_stage(self, report_path: str, json_path: str) -> str:
        """从文件名推断阶段。"""
        combined = (report_path + json_path).upper()
        for stage in ("Q1", "Q2", "Q3", "Q4", "Q5"):
            if stage in combined:
                return stage
        return "UNKNOWN"

    def _extract_json_key_values(self, data: dict[str, Any], stage: str) -> dict[str, Any]:
        """提取 JSON 中阶段关键字段的数值。"""
        fields = _get_stage_key_fields(stage)
        values: dict[str, Any] = {}
        for field in fields:
            val = _resolve_json_value_with_fallbacks(data, field, stage)
            if val is not None:
                values[field] = val
        # 如果没有找到关键字段，回退到扁平化所有数值
        if not values:
            flat = _flatten_json(data)
            for k, v in flat.items():
                if _is_numeric(v) or isinstance(v, str):
                    values[k] = v
        return values

    def _result_to_dict(self, result: VerifyResult) -> dict[str, Any]:
        return {
            "stage": result.stage,
            "report_path": result.report_path,
            "json_path": result.json_path,
            "passed": result.passed,
            "summary": {
                "json_numeric_count": result.json_numeric_count,
                "report_numeric_count": result.report_numeric_count,
                "matched_count": result.matched_count,
                "diff_count": len(result.diffs),
            },
            "diffs": [asdict(d) for d in result.diffs],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="报告-JSON 双向数值校验器")
    parser.add_argument("--report", type=Path, required=True, help="报告文件路径（Markdown）")
    parser.add_argument("--json", type=Path, required=True, help="JSON 产物路径")
    parser.add_argument("--stage", choices=["Q1", "Q2", "Q3", "Q4", "Q5"], help="阶段标识（自动推断）")
    parser.add_argument("--output", type=Path, help="输出 JSON 路径")
    args = parser.parse_args()

    verifier = BidirectionalVerifier()
    result = verifier.verify(args.report, args.json, args.stage)

    # 打印结果
    print(f"\n{'='*60}")
    print(f"双向校验结果 — {result['stage']}")
    print(f"{'='*60}")
    print(f"报告: {result['report_path']}")
    print(f"JSON: {result['json_path']}")
    print(f"JSON 数值数: {result['summary']['json_numeric_count']}")
    print(f"报告数值数: {result['summary']['report_numeric_count']}")
    print(f"匹配数: {result['summary']['matched_count']}")
    print(f"差异数: {result['summary']['diff_count']}")
    print(f"总体: {'[PASS] 通过' if result['passed'] else '[FAIL] 未通过'}")
    if result["diffs"]:
        print(f"\n差异列表:")
        for d in result["diffs"]:
            print(f"  [{d['direction']}] {d['field_path']}: {d['message']}")
    print(f"{'='*60}")

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    # 内置测试用例
    import tempfile
    import os

    def _run_test() -> None:
        """运行内置测试用例。"""
        print("\n" + "=" * 60)
        print("运行内置测试用例")
        print("=" * 60)

        # 测试用例 1: Q1 一致场景
        q1_json = {
            "macro_rating": "偏空",
            "position_coefficient": 0.40,
            "macro_probability": {"up_1m": 0.45, "up_3m": 0.45, "up_6m": 0.45},
            "market_stage": "过热期",
        }
        q1_report = """# Q1 宏观方向预测
**仓位系数**: 0.40
| 偏空 | 0.40 | 30-40% | 30% | 10% | 60% |
1个月概率为 0.45
3个月概率为 0.45
6个月概率为 0.45
市场阶段: 过热期
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            jpath = os.path.join(tmpdir, "q1.json")
            rpath = os.path.join(tmpdir, "q1.md")
            with open(jpath, "w", encoding="utf-8") as f:
                json.dump(q1_json, f)
            with open(rpath, "w", encoding="utf-8") as f:
                f.write(q1_report)

            verifier = BidirectionalVerifier()
            res = verifier.verify(rpath, jpath, "Q1")
            assert res["passed"] is True, f"Q1 一致测试失败: {res['diffs']}"
            print("[PASS] 测试通过: Q1 一致场景")

        # 测试用例 2: Q1 不一致场景（概率偏差 > 0.01）
        q1_report_bad = """# Q1 宏观方向预测
**仓位系数**: 0.40
1个月概率为 0.42
3个月概率为 0.45
6个月概率为 0.45
市场阶段: 过热期
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            jpath = os.path.join(tmpdir, "q1.json")
            rpath = os.path.join(tmpdir, "q1.md")
            with open(jpath, "w", encoding="utf-8") as f:
                json.dump(q1_json, f)
            with open(rpath, "w", encoding="utf-8") as f:
                f.write(q1_report_bad)

            verifier = BidirectionalVerifier()
            res = verifier.verify(rpath, jpath, "Q1")
            assert res["passed"] is False, "Q1 不一致测试应失败"
            diff_fields = [d["field_path"] for d in res["diffs"]]
            assert any("up_1m" in f for f in diff_fields), f"应检测到 up_1m 差异: {diff_fields}"
            print("[PASS] 测试通过: Q1 不一致场景（概率偏差>0.01）")

        # 测试用例 3: Q3 一致场景
        q3_json = {
            "valuation": {"target_price": 4.15, "upside": -11.5},
            "recommendation": {"rating": "持有/谨慎"},
        }
        q3_report = """# Q3 个股深度筛选
目标价: 4.15 元
Upside: -11.5%
评级: 持有/谨慎
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            jpath = os.path.join(tmpdir, "q3.json")
            rpath = os.path.join(tmpdir, "q3.md")
            with open(jpath, "w", encoding="utf-8") as f:
                json.dump(q3_json, f)
            with open(rpath, "w", encoding="utf-8") as f:
                f.write(q3_report)

            verifier = BidirectionalVerifier()
            res = verifier.verify(rpath, jpath, "Q3")
            assert res["passed"] is True, f"Q3 一致测试失败: {res['diffs']}"
            print("[PASS] 测试通过: Q3 一致场景")

        # 测试用例 4: 价格偏差 > 0.01
        q3_report_price_bad = """# Q3 个股深度筛选
目标价: 4.20 元
Upside: -11.5%
评级: 持有/谨慎
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            jpath = os.path.join(tmpdir, "q3.json")
            rpath = os.path.join(tmpdir, "q3.md")
            with open(jpath, "w", encoding="utf-8") as f:
                json.dump(q3_json, f)
            with open(rpath, "w", encoding="utf-8") as f:
                f.write(q3_report_price_bad)

            verifier = BidirectionalVerifier()
            res = verifier.verify(rpath, jpath, "Q3")
            assert res["passed"] is False, "Q3 价格不一致测试应失败"
            print("[PASS] 测试通过: Q3 价格偏差>0.01 场景")

        # 测试用例 5: 报告独有数值（反向比对）
        # 使用表格格式确保被提取: | 额外仓位 | 0.99 |
        q1_report_extra = """# Q1 宏观方向预测
**仓位系数**: 0.40
1个月概率为 0.45
3个月概率为 0.45
6个月概率为 0.45
市场阶段: 过热期
| 额外仓位 | 0.99 |
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            jpath = os.path.join(tmpdir, "q1.json")
            rpath = os.path.join(tmpdir, "q1.md")
            with open(jpath, "w", encoding="utf-8") as f:
                json.dump(q1_json, f)
            with open(rpath, "w", encoding="utf-8") as f:
                f.write(q1_report_extra)

            verifier = BidirectionalVerifier()
            res = verifier.verify(rpath, jpath, "Q1")
            # 0.99 在 JSON 中没有对应，应触发 report_only
            assert any(d["direction"] == "report_only" for d in res["diffs"]), "应检测到报告独有数值"
            print("[PASS] 测试通过: 报告独有数值检测")

        print("\n所有测试用例通过！")

    _run_test()

    # 若命令行传参，执行主逻辑
    import sys
    if len(sys.argv) > 1:
        main()
