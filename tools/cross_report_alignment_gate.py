#!/usr/bin/env python3
"""
Cross Report Alignment Gate — 自动校验 Q1→Q2→Q3→Q4→Q5 之间的关键参数一致性。

用法:
    python tools/cross_report_alignment_gate.py --report-dir 报告 --date 2026-05-22
    python tools/cross_report_alignment_gate.py --report-dir 报告 --date 2026-05-21
"""
from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Optional


@dataclass
class AlignmentRule:
    """单条跨报告对齐规则定义。"""
    name: str
    source: str          # 如 "Q1.a_track_limit"
    target: str          # 如 "Q2.sum(a_track_positions)"
    operator: str        # >=, <=, ==, compatible
    tolerance: float
    severity: str        # P0, P1, P2


@dataclass
class AlignmentDiff:
    """单条规则的对齐差异记录。"""
    rule_name: str
    severity: str
    source_value: Any
    target_value: Any
    operator: str
    passed: bool
    message: str
    warning: bool = False  # 兼容性的警告级别（如 Q3回避 vs Q5持有）


@dataclass
class AlignmentResult:
    """对齐校验结果。"""
    date: str
    report_dir: str
    passed: bool
    diffs: list[AlignmentDiff] = field(default_factory=list)
    rules_checked: int = 0
    rules_passed: int = 0
    p0_failed: int = 0
    p1_failed: int = 0


# 预定义的对齐规则表（基于题目要求）
ALIGNMENT_RULES: list[AlignmentRule] = [
    AlignmentRule(
        name="A轨仓位不超上限",
        source="Q1.a_track_limit",
        target="Q2.sum(a_track_positions)",
        operator=">=",
        tolerance=0,
        severity="P0",
    ),
    AlignmentRule(
        name="B轨仓位不超上限",
        source="Q1.b_track_limit",
        target="Q2.sum(b_track_positions)",
        operator=">=",
        tolerance=0,
        severity="P0",
    ),
    AlignmentRule(
        name="总仓位不超系数",
        source="Q1.position_coefficient",
        target="Q2.sum(all_positions)",
        operator=">=",
        tolerance=0,
        severity="P0",
    ),
    AlignmentRule(
        name="目标价一致",
        source="Q3.target_price",
        target="Q5.target_price_1",
        operator="==",
        tolerance=0.01,
        severity="P1",
    ),
    AlignmentRule(
        name="止损价一致",
        source="Q3.stop_loss",
        target="Q5.stop_loss",
        operator="==",
        tolerance=0.01,
        severity="P1",
    ),
    AlignmentRule(
        name="操作建议兼容",
        source="Q3.recommendation",
        target="Q5.final_decision",
        operator="compatible",
        tolerance=0,
        severity="P1",
    ),
    AlignmentRule(
        name="板块仓位≥个股仓位",
        source="Q2.sector_position",
        target="Q3.stock_position",
        operator=">=",
        tolerance=0,
        severity="P1",
    ),
]


def _parse_percentage(val: Any) -> Optional[float]:
    """将百分比字符串（如 '15%', '0.15'）解析为浮点数。"""
    if val is None:
        return None
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        # 如果已经大于1，假设是百分比形式（如15表示15%）
        if val > 1.0:
            return val / 100.0
        return float(val)
    if isinstance(val, str):
        s = val.strip().replace("%", "")
        try:
            f = float(s)
            if f > 1.0:
                return f / 100.0
            return f
        except ValueError:
            return None
    return None


def _resolve_json_value(data: dict[str, Any], path: str) -> Any:
    """按点分隔路径从字典中取值。"""
    parts = path.split(".")
    current: Any = data
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _safe_float(val: Any) -> Optional[float]:
    """安全转 float。"""
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    try:
        return float(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _normalize_recommendation(val: Any) -> Optional[str]:
    """标准化操作建议字符串。"""
    if val is None:
        return None
    s = str(val).strip()
    # 提取核心动作词
    if "回避" in s or "卖出" in s:
        return "回避"
    if "买入" in s:
        return "买入"
    if "持有" in s or "观望" in s or "谨慎" in s:
        return "持有"
    return s


class DataResolver:
    """跨阶段数据解析器，支持从多种实际 JSON 格式中提取所需字段。"""

    def __init__(
        self,
        q1_data: Optional[dict[str, Any]] = None,
        q2_data: Optional[dict[str, Any]] = None,
        q3_data: Optional[dict[str, Any]] = None,
        q4_data: Optional[dict[str, Any]] = None,
        q5_data: Optional[dict[str, Any]] = None,
    ) -> None:
        self.data = {
            "Q1": q1_data or {},
            "Q2": q2_data or {},
            "Q3": q3_data or {},
            "Q4": q4_data or {},
            "Q5": q5_data or {},
        }

    def resolve(self, expr: str) -> Any:
        """解析表达式并返回值。

        支持的表达式格式:
            Q1.a_track_limit              -> 直接字段
            Q2.sum(a_track_positions)     -> 聚合计算
            Q3.target_price               -> 直接字段
        """
        expr = expr.strip()
        # 匹配 sum(...) 模式
        sum_match = re.match(r"^(Q\d)\.sum\(([^)]+)\)$", expr)
        if sum_match:
            stage = sum_match.group(1)
            inner = sum_match.group(2)
            return self._resolve_sum(stage, inner)

        # 匹配直接字段
        direct_match = re.match(r"^(Q\d)\.(.+)$", expr)
        if direct_match:
            stage = direct_match.group(1)
            field_path = direct_match.group(2)
            return self._resolve_direct(stage, field_path)

        return None

    def _resolve_direct(self, stage: str, field_path: str) -> Any:
        """解析直接字段，支持备选路径。"""
        data = self.data.get(stage, {})
        val = _resolve_json_value(data, field_path)
        if val is not None:
            return val

        # 备选路径映射
        fallbacks: dict[str, dict[str, list[str]]] = {
            "Q1": {
                "a_track_limit": ["a_track_limit", "a_track_limit_pct", "position_coefficient"],
                "b_track_limit": ["b_track_limit", "b_track_limit_pct"],
                "position_coefficient": ["position_coefficient"],
            },
            "Q2": {
                "sector_position": ["top_sector.position_limit", "top_sector.position"],
            },
            "Q3": {
                "target_price": [
                    "valuation.target_price",
                    "trading_elements.target_prices.t1",
                    "recommended_stocks[0].trading_elements.target_prices.t1",
                ],
                "stop_loss": [
                    "trading_elements.stop_loss",
                    "recommended_stocks[0].trading_elements.stop_loss",
                ],
                "recommendation": [
                    "recommendation.rating",
                    "recommendation",
                    "recommended_stocks[0].recommendation",
                ],
                "stock_position": [
                    "valuation.position_limit",
                    "position_limit",
                    "recommended_stocks[0].trading_elements.position_limit",
                ],
            },
            "Q4": {
                "audit_tier": ["verdict", "audit_tier"],
                "model_audit_result.audit_passed": ["fresh_context_completed", "model_audit_result.audit_passed"],
            },
            "Q5": {
                "target_price_1": ["backtest_result.target_price_1", "target_price_1"],
                "stop_loss": ["backtest_result.stop_loss", "stop_loss"],
                "final_decision": ["backtest_result.final_decision", "final_decision"],
            },
        }

        stage_fallbacks = fallbacks.get(stage, {})
        for alt in stage_fallbacks.get(field_path, []):
            val = _resolve_json_value(data, alt)
            if val is not None:
                return val
        return None

    def _resolve_sum(self, stage: str, inner: str) -> Optional[float]:
        """解析聚合表达式。"""
        data = self.data.get(stage, {})
        if stage == "Q2":
            if inner == "a_track_positions":
                return self._sum_track_positions(data, "A轨")
            if inner == "b_track_positions":
                return self._sum_track_positions(data, "B轨")
            if inner == "all_positions":
                a_sum = self._sum_track_positions(data, "A轨") or 0.0
                b_sum = self._sum_track_positions(data, "B轨") or 0.0
                return a_sum + b_sum
        return None

    def _sum_track_positions(self, data: dict[str, Any], tier: str) -> Optional[float]:
        """计算指定轨道的仓位总和。"""
        total = 0.0
        found = False
        counted_names: set[str] = set()

        # 从 sector_ranking 提取（优先完整列表，避免和 top_sector 重复）
        ranking = data.get("sector_ranking", [])
        if isinstance(ranking, list):
            for item in ranking:
                if isinstance(item, dict) and item.get("tier") == tier:
                    name = item.get("name", "")
                    limit = _parse_percentage(item.get("position_limit"))
                    if limit is not None:
                        total += limit
                        found = True
                        if name:
                            counted_names.add(name)

        # 从 top_sector 提取（若未在 ranking 中统计过）
        top_sector = data.get("top_sector", {})
        if isinstance(top_sector, dict) and top_sector.get("tier") == tier:
            name = top_sector.get("name", "")
            if name not in counted_names:
                limit = _parse_percentage(top_sector.get("position_limit"))
                if limit is not None:
                    total += limit
                    found = True

        # 从 tier3_candidates 估算（降级策略）
        if not found:
            candidates = data.get("tier3_candidates", {})
            if isinstance(candidates, dict):
                for sector_name, stocks in candidates.items():
                    is_target_tier = False
                    if isinstance(ranking, list):
                        for r in ranking:
                            if r.get("name") == sector_name and r.get("tier") == tier:
                                is_target_tier = True
                                break
                    if not is_target_tier and isinstance(top_sector, dict):
                        if top_sector.get("name") == sector_name and top_sector.get("tier") == tier:
                            is_target_tier = True
                    if is_target_tier and isinstance(stocks, list):
                        total += len(stocks) * 0.05
                        found = True

        return total if found else None


class CrossReportAlignmentGate:
    """跨报告对齐门控。"""

    ALIGNMENT_RULES = ALIGNMENT_RULES

    def __init__(self) -> None:
        self.diffs: list[AlignmentDiff] = []

    def check_alignment(self, report_dir: str | Path, date_str: str) -> dict[str, Any]:
        """执行跨报告对齐校验。

        Args:
            report_dir: 报告/产物根目录，通常包含 data/summary 子目录。
            date_str: 日期字符串（如 2026-05-22）。

        Returns:
            对齐校验报告字典。
        """
        report_dir = Path(report_dir)
        self.diffs = []

        # 1. 加载 Q1~Q5 JSON 数据
        q_data = self._load_stage_data(report_dir, date_str)
        resolver = DataResolver(
            q1_data=q_data.get("Q1"),
            q2_data=q_data.get("Q2"),
            q3_data=q_data.get("Q3"),
            q4_data=q_data.get("Q4"),
            q5_data=q_data.get("Q5"),
        )

        rules_passed = 0
        p0_failed = 0
        p1_failed = 0

        # 2. 逐条执行规则
        for rule in self.ALIGNMENT_RULES:
            source_val = resolver.resolve(rule.source)
            target_val = resolver.resolve(rule.target)

            diff = self._evaluate_rule(rule, source_val, target_val)
            self.diffs.append(diff)
            if diff.passed:
                rules_passed += 1
            else:
                if rule.severity == "P0":
                    p0_failed += 1
                elif rule.severity == "P1":
                    p1_failed += 1

        overall_passed = p0_failed == 0 and p1_failed == 0
        result = AlignmentResult(
            date=date_str,
            report_dir=str(report_dir),
            passed=overall_passed,
            diffs=self.diffs,
            rules_checked=len(self.ALIGNMENT_RULES),
            rules_passed=rules_passed,
            p0_failed=p0_failed,
            p1_failed=p1_failed,
        )
        return self._result_to_dict(result)

    def _load_stage_data(self, report_dir: Path, date_str: str) -> dict[str, dict[str, Any]]:
        """加载指定日期的各阶段 JSON 数据。"""
        q_data: dict[str, dict[str, Any]] = {}
        summary_dir = report_dir / "data" / "summary"

        # 尝试多种命名模式
        patterns = {
            "Q1": [f"q1_output_{date_str}.json", f"q1_output_{date_str.replace('-', '')}.json"],
            "Q2": [f"q2_output_{date_str}.json", f"q2_output_{date_str.replace('-', '')}.json"],
            "Q3": [f"q3_output_{date_str}.json", f"q3_output_{date_str.replace('-', '')}.json"],
            "Q4": [f"q4_output_{date_str}.json", f"q4_output_{date_str.replace('-', '')}.json"],
            "Q5": [f"q5_output_{date_str}.json", f"q5_output_{date_str.replace('-', '')}.json"],
        }

        for stage, files in patterns.items():
            for fname in files:
                fpath = summary_dir / fname
                if fpath.exists():
                    try:
                        with open(fpath, "r", encoding="utf-8") as f:
                            q_data[stage] = json.load(f)
                        break
                    except (json.JSONDecodeError, OSError):
                        continue

        # 对于 Q3，如果没有直接匹配，尝试带股票名的文件
        if "Q3" not in q_data:
            for fpath in summary_dir.glob(f"q3_output_{date_str}*.json"):
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        q_data["Q3"] = json.load(f)
                    break
                except (json.JSONDecodeError, OSError):
                    continue

        return q_data

    def _evaluate_rule(self, rule: AlignmentRule, source_val: Any, target_val: Any) -> AlignmentDiff:
        """评估单条规则。"""
        if source_val is None or target_val is None:
            return AlignmentDiff(
                rule_name=rule.name,
                severity=rule.severity,
                source_value=source_val,
                target_value=target_val,
                operator=rule.operator,
                passed=False,
                message=f"数据缺失: source={source_val}, target={target_val}",
            )

        if rule.operator == "compatible":
            return self._check_compatible(rule, source_val, target_val)

        sfloat = _safe_float(source_val)
        if sfloat is None:
            sfloat = _parse_percentage(source_val)
        tfloat = _safe_float(target_val)
        if tfloat is None:
            tfloat = _parse_percentage(target_val)

        if sfloat is None or tfloat is None:
            return AlignmentDiff(
                rule_name=rule.name,
                severity=rule.severity,
                source_value=source_val,
                target_value=target_val,
                operator=rule.operator,
                passed=False,
                message=f"数值转换失败: source={source_val}, target={target_val}",
            )

        passed = False
        message = ""

        if rule.operator == ">=":
            passed = sfloat + rule.tolerance >= tfloat
            message = f"{sfloat} >= {tfloat} (容差 {rule.tolerance})"
        elif rule.operator == "<=":
            passed = sfloat - rule.tolerance <= tfloat
            message = f"{sfloat} <= {tfloat} (容差 {rule.tolerance})"
        elif rule.operator == "==":
            passed = abs(sfloat - tfloat) <= rule.tolerance
            message = f"|{sfloat} - {tfloat}| = {abs(sfloat - tfloat)} <= {rule.tolerance}"
        else:
            message = f"未知操作符: {rule.operator}"

        if not passed:
            message = f"[FAIL] {message}"

        return AlignmentDiff(
            rule_name=rule.name,
            severity=rule.severity,
            source_value=sfloat,
            target_value=tfloat,
            operator=rule.operator,
            passed=passed,
            message=message,
        )

    def _check_compatible(self, rule: AlignmentRule, source_val: Any, target_val: Any) -> AlignmentDiff:
        """检查操作建议兼容性。"""
        s_rec = _normalize_recommendation(source_val)
        t_rec = _normalize_recommendation(target_val)

        if s_rec is None or t_rec is None:
            return AlignmentDiff(
                rule_name=rule.name,
                severity=rule.severity,
                source_value=source_val,
                target_value=target_val,
                operator=rule.operator,
                passed=False,
                message=f"无法解析操作建议: source={source_val}, target={target_val}",
            )

        passed = False
        warning = False
        message = f"Q3={s_rec}, Q5={t_rec}"

        if s_rec == "回避" and t_rec == "回避":
            passed = True
        elif s_rec == "买入" and t_rec == "买入":
            passed = True
        elif s_rec == "持有":
            if t_rec in ("持有", "回避"):
                passed = True
        elif s_rec == "回避" and t_rec == "持有":
            passed = True
            warning = True
            message = f"[WARN] Q3回避而Q5持有，需解释原因: {message}"
        elif s_rec == "买入" and t_rec == "回避":
            passed = False
            message = f"[FAIL] 买入不兼容回避: {message}"
        else:
            passed = True
            message = f"[INFO] 默认兼容: {message}"

        return AlignmentDiff(
            rule_name=rule.name,
            severity=rule.severity,
            source_value=s_rec,
            target_value=t_rec,
            operator=rule.operator,
            passed=passed,
            message=message,
            warning=warning,
        )

    def _result_to_dict(self, result: AlignmentResult) -> dict[str, Any]:
        return {
            "date": result.date,
            "report_dir": result.report_dir,
            "passed": result.passed,
            "summary": {
                "rules_checked": result.rules_checked,
                "rules_passed": result.rules_passed,
                "p0_failed": result.p0_failed,
                "p1_failed": result.p1_failed,
            },
            "diffs": [asdict(d) for d in result.diffs],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="跨报告对齐门控")
    parser.add_argument("--report-dir", type=Path, required=True, help="报告根目录（含 data/summary）")
    parser.add_argument("--date", type=str, required=True, help="日期（如 2026-05-22）")
    parser.add_argument("--output", type=Path, help="输出 JSON 路径")
    args = parser.parse_args()

    gate = CrossReportAlignmentGate()
    result = gate.check_alignment(args.report_dir, args.date)

    print(f"\n{'='*60}")
    print(f"跨报告对齐校验 — {result['date']}")
    print(f"{'='*60}")
    print(f"目录: {result['report_dir']}")
    print(f"规则检查: {result['summary']['rules_checked']}")
    print(f"通过: {result['summary']['rules_passed']}")
    print(f"P0 失败: {result['summary']['p0_failed']}")
    print(f"P1 失败: {result['summary']['p1_failed']}")
    print(f"总体: {'[PASS] 通过' if result['passed'] else '[FAIL] 未通过'}")
    if result["diffs"]:
        print(f"\n差异列表:")
        for d in result["diffs"]:
            status = "[WARN]" if d.get("warning") else ("[PASS]" if d["passed"] else "[FAIL]")
            print(f"  {status} [{d['severity']}] {d['rule_name']}: {d['message']}")
    print(f"{'='*60}")

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    # 内置测试用例
    import tempfile

    def _run_tests() -> None:
        print("\n" + "=" * 60)
        print("运行内置测试用例")
        print("=" * 60)

        # 测试用例 1: A轨仓位不超上限（通过场景）
        q1 = {"a_track_limit": 0.20, "b_track_limit": 0.10, "position_coefficient": 0.40}
        q2 = {
            "top_sector": {"name": "面板", "tier": "A轨", "position_limit": "15%"},
            "sector_ranking": [
                {"name": "面板", "tier": "A轨", "position_limit": "15%"},
                {"name": "电力", "tier": "A轨", "position_limit": "5%"},
            ],
        }
        resolver = DataResolver(q1_data=q1, q2_data=q2)
        assert resolver.resolve("Q1.a_track_limit") == 0.20
        assert resolver.resolve("Q2.sum(a_track_positions)") == 0.20  # 15% + 5%
        print("[PASS] 测试: A轨仓位求和")

        gate = CrossReportAlignmentGate()
        diff = gate._evaluate_rule(
            ALIGNMENT_RULES[0],  # A轨仓位不超上限
            resolver.resolve("Q1.a_track_limit"),
            resolver.resolve("Q2.sum(a_track_positions)"),
        )
        assert diff.passed is True, f"应通过: {diff.message}"
        print("[PASS] 测试: A轨仓位不超上限（通过）")

        # 测试用例 2: A轨仓位超限（失败场景）
        q2_bad = {
            "top_sector": {"name": "面板", "tier": "A轨", "position_limit": "15%"},
            "sector_ranking": [
                {"name": "面板", "tier": "A轨", "position_limit": "15%"},
                {"name": "电力", "tier": "A轨", "position_limit": "10%"},
            ],
        }
        resolver2 = DataResolver(q1_data=q1, q2_data=q2_bad)
        diff2 = gate._evaluate_rule(
            ALIGNMENT_RULES[0],
            resolver2.resolve("Q1.a_track_limit"),
            resolver2.resolve("Q2.sum(a_track_positions)"),
        )
        assert diff2.passed is False, f"应失败: {diff2.message}"
        print("[PASS] 测试: A轨仓位不超上限（超限失败）")

        # 测试用例 3: 目标价一致（通过）
        q3 = {"valuation": {"target_price": 4.15}}
        q5 = {"backtest_result": {"target_price_1": 4.15}}
        diff3 = gate._evaluate_rule(
            ALIGNMENT_RULES[3],  # 目标价一致
            DataResolver(q3_data=q3).resolve("Q3.target_price"),
            DataResolver(q5_data=q5).resolve("Q5.target_price_1"),
        )
        assert diff3.passed is True, f"应通过: {diff3.message}"
        print("[PASS] 测试: 目标价一致（通过）")

        # 测试用例 4: 目标价不一致（失败）
        q5_bad = {"backtest_result": {"target_price_1": 4.20}}
        diff4 = gate._evaluate_rule(
            ALIGNMENT_RULES[3],
            DataResolver(q3_data=q3).resolve("Q3.target_price"),
            DataResolver(q5_data=q5_bad).resolve("Q5.target_price_1"),
        )
        assert diff4.passed is False, f"应失败: {diff4.message}"
        print("[PASS] 测试: 目标价不一致（失败）")

        # 测试用例 5: 止损价一致
        q3_sl = {"trading_elements": {"stop_loss": 3.50}}
        q5_sl = {"backtest_result": {"stop_loss": 3.50}}
        diff5 = gate._evaluate_rule(
            ALIGNMENT_RULES[4],  # 止损价一致
            DataResolver(q3_data=q3_sl).resolve("Q3.stop_loss"),
            DataResolver(q5_data=q5_sl).resolve("Q5.stop_loss"),
        )
        assert diff5.passed is True, f"应通过: {diff5.message}"
        print("[PASS] 测试: 止损价一致（通过）")

        # 测试用例 6: 止损价不一致（失败）
        q5_sl_bad = {"backtest_result": {"stop_loss": 4.00}}
        diff6 = gate._evaluate_rule(
            ALIGNMENT_RULES[4],
            DataResolver(q3_data=q3_sl).resolve("Q3.stop_loss"),
            DataResolver(q5_data=q5_sl_bad).resolve("Q5.stop_loss"),
        )
        assert diff6.passed is False, f"应失败: {diff6.message}"
        print("[PASS] 测试: 止损价不一致（失败）")

        # 测试用例 7: 操作建议兼容（买入-买入 通过）
        diff7 = gate._evaluate_rule(
            ALIGNMENT_RULES[5],  # 操作建议兼容
            "买入",
            "买入",
        )
        assert diff7.passed is True
        print("[PASS] 测试: 操作建议兼容（买入-买入）")

        # 测试用例 8: 操作建议兼容（买入-回避 失败）
        diff8 = gate._evaluate_rule(
            ALIGNMENT_RULES[5],
            "买入",
            "回避",
        )
        assert diff8.passed is False
        print("[PASS] 测试: 操作建议兼容（买入-回避 失败）")

        # 测试用例 9: 操作建议兼容（回避-持有 警告）
        diff9 = gate._evaluate_rule(
            ALIGNMENT_RULES[5],
            "回避",
            "持有",
        )
        assert diff9.passed is True
        assert diff9.warning is True
        print("[PASS] 测试: 操作建议兼容（回避-持有 警告）")

        # 测试用例 10: 板块仓位>=个股仓位（通过）
        q2_pos = {"top_sector": {"position_limit": "10%"}}
        q3_pos = {"valuation": {"position_limit": "5%"}}
        diff10 = gate._evaluate_rule(
            ALIGNMENT_RULES[6],  # 板块仓位>=个股仓位
            DataResolver(q2_data=q2_pos).resolve("Q2.sector_position"),
            DataResolver(q3_data=q3_pos).resolve("Q3.stock_position"),
        )
        assert diff10.passed is True, f"应通过: {diff10.message}"
        print("[PASS] 测试: 板块仓位>=个股仓位（通过）")

        # 测试用例 11: 总仓位不超系数
        q1_total = {"position_coefficient": 0.40}
        q2_total = {
            "top_sector": {"tier": "A轨", "position_limit": "15%"},
            "sector_ranking": [
                {"tier": "A轨", "position_limit": "15%"},
                {"tier": "B轨", "position_limit": "10%"},
            ],
        }
        diff11 = gate._evaluate_rule(
            ALIGNMENT_RULES[2],  # 总仓位不超系数
            DataResolver(q1_data=q1_total).resolve("Q1.position_coefficient"),
            DataResolver(q2_data=q2_total).resolve("Q2.sum(all_positions)"),
        )
        assert diff11.passed is True, f"应通过: {diff11.message}"
        print("[PASS] 测试: 总仓位不超系数（通过）")

        # 测试用例 12: 实际文件加载测试
        with tempfile.TemporaryDirectory() as tmpdir:
            summary_dir = Path(tmpdir) / "data" / "summary"
            summary_dir.mkdir(parents=True)

            with open(summary_dir / "q1_output_2026-05-22.json", "w", encoding="utf-8") as f:
                json.dump({"position_coefficient": 0.40, "a_track_limit": 0.20}, f)
            with open(summary_dir / "q2_output_2026-05-22.json", "w", encoding="utf-8") as f:
                json.dump({
                    "top_sector": {"tier": "A轨", "position_limit": "25%"},
                    "sector_ranking": [{"tier": "A轨", "position_limit": "25%"}],
                }, f)

            gate2 = CrossReportAlignmentGate()
            res = gate2.check_alignment(tmpdir, "2026-05-22")
            assert res["passed"] is False
            assert res["summary"]["p0_failed"] >= 1
            print("[PASS] 测试: 实际文件加载与超限检测")

        print("\n所有测试用例通过!")

    _run_tests()

    import sys
    if len(sys.argv) > 1:
        main()
