#!/usr/bin/env python3
"""
计算审计日志器 v1.0
强制核心计算过程输出结构化审计日志，确保可复现。

用法:
    python tools/calculation_audit_logger.py
    # 作为库导入使用:
    from tools.calculation_audit_logger import CalculationAuditLog
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional, Union


class CalculationMethod(str, Enum):
    """支持的计算类型枚举。"""

    MACRO_SCORE = "macro_score"
    TARGET_PRICE = "target_price"
    POSITION_LIMIT = "position_limit"
    PB_ROE = "pb_roe"


@dataclass
class CalculationStep:
    """单个计算步骤的记录。"""

    name: str
    value: float
    weight: Optional[float] = None
    formula: Optional[str] = None
    notes: str = ""


@dataclass
class AuditLogEntry:
    """一条完整审计日志条目。"""

    method: str
    method_name: str
    timestamp: str
    steps: list[dict[str, Any]]
    calculation: str
    final_value: float
    reported_value: Optional[float] = None
    discrepancy: Optional[float] = None
    discrepancy_reason: Optional[str] = None
    meta: dict[str, Any] = field(default_factory=dict)


class CalculationAuditLog:
    """
    计算审计日志类，支持链式调用记录计算步骤。

    示例:
        >>> log = CalculationAuditLog(CalculationMethod.TARGET_PRICE)
        >>> log.record_step("PE估值", 3.5, weight=0.4, formula="PE=10, EPS=0.35") \
        ...     .record_step("PB估值", 4.8, weight=0.3, formula="PB=1.2, BVPS=4.0") \
        ...     .record_step("DCF估值", 4.2, weight=0.3, formula="DCF模型")
        >>> result = log.compute_final(reported_value=4.15)
        >>> print(result["discrepancy"])
    """

    _METHOD_NAMES: dict[CalculationMethod, str] = {
        CalculationMethod.MACRO_SCORE: "MacroScore 8因子加权计算",
        CalculationMethod.TARGET_PRICE: "目标价加权计算",
        CalculationMethod.POSITION_LIMIT: "仓位限制推导",
        CalculationMethod.PB_ROE: "PB-ROE估值",
    }

    def __init__(
        self,
        method: CalculationMethod,
        meta: Optional[dict[str, Any]] = None,
    ) -> None:
        """
        初始化审计日志。

        Args:
            method: 计算方法类型。
            meta: 额外的元数据（如股票代码、报告日期等）。
        """
        self._method = method
        self._steps: list[CalculationStep] = []
        self._meta = meta or {}
        self._final_value: Optional[float] = None

    def record_step(
        self,
        name: str,
        value: float,
        weight: Optional[float] = None,
        formula: Optional[str] = None,
        notes: str = "",
    ) -> "CalculationAuditLog":
        """
        记录一个计算步骤，支持链式调用。

        Args:
            name: 步骤名称。
            value: 该步骤的计算值。
            weight: 该步骤的权重（如适用）。
            formula: 使用的公式或说明。
            notes: 额外备注。

        Returns:
            返回自身以支持链式调用。
        """
        self._steps.append(
            CalculationStep(
                name=name,
                value=float(value),
                weight=float(weight) if weight is not None else None,
                formula=formula,
                notes=notes,
            )
        )
        return self

    def _build_formula(self) -> str:
        """根据步骤构建完整计算公式字符串。"""
        if not self._steps:
            return "未记录步骤"

        parts: list[str] = []
        weighted_parts: list[str] = []
        has_weight = any(s.weight is not None for s in self._steps)

        for s in self._steps:
            if s.formula:
                parts.append(f"{s.name}({s.formula})={s.value:.6g}")
            else:
                parts.append(f"{s.name}={s.value:.6g}")

            if s.weight is not None:
                weighted_parts.append(f"({s.value:.6g}×{s.weight:.6g})")
            else:
                weighted_parts.append(f"{s.value:.6g}")

        if has_weight:
            calc = " + ".join(weighted_parts)
            return f"步骤: {' | '.join(parts)}; 加权求和: {calc}"
        else:
            # 默认求平均或简单累加，根据method决定
            if self._method == CalculationMethod.MACRO_SCORE:
                calc = " + ".join(weighted_parts)
                return f"步骤: {' | '.join(parts)}; 加权求和: {calc}"
            else:
                calc = " + ".join(weighted_parts)
                return f"步骤: {' | '.join(parts)}; 求和: {calc}"

    def _compute_final_value(self) -> float:
        """根据步骤自动计算最终结果。"""
        if not self._steps:
            return 0.0

        has_weight = any(s.weight is not None for s in self._steps)

        if has_weight or self._method == CalculationMethod.MACRO_SCORE:
            total_weight = 0.0
            weighted_sum = 0.0
            for s in self._steps:
                w = s.weight if s.weight is not None else 1.0
                weighted_sum += s.value * w
                total_weight += w
            if total_weight == 0.0:
                return 0.0
            return weighted_sum / total_weight if self._method == CalculationMethod.MACRO_SCORE else weighted_sum
        else:
            # 简单求和（如目标价多方法加权求和）
            return sum(s.value for s in self._steps)

    def compute_final(
        self,
        reported_value: Optional[float] = None,
        discrepancy_reason: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        自动汇总所有步骤并输出审计日志。

        Args:
            reported_value: 报告中声称的值（如有偏差需标注）。
            discrepancy_reason: 偏差原因说明。

        Returns:
            包含完整审计信息的字典（可直接序列化为JSON/YAML）。
        """
        final_value = self._compute_final_value()
        self._final_value = final_value

        discrepancy: Optional[float] = None
        actual_reason: Optional[str] = None

        if reported_value is not None:
            discrepancy = final_value - reported_value
            if not math.isclose(final_value, reported_value, rel_tol=1e-5, abs_tol=1e-6):
                actual_reason = discrepancy_reason or "计算值与报告值存在偏差，请核查四舍五入或权重配置"
            else:
                actual_reason = None
        else:
            actual_reason = None

        entry = AuditLogEntry(
            method=self._method.value,
            method_name=self._METHOD_NAMES.get(self._method, self._method.value),
            timestamp=datetime.now().isoformat(),
            steps=[asdict(s) for s in self._steps],
            calculation=self._build_formula(),
            final_value=final_value,
            reported_value=reported_value,
            discrepancy=discrepancy,
            discrepancy_reason=actual_reason,
            meta=self._meta,
        )

        return asdict(entry)

    def save(
        self,
        output_path: Union[str, Path],
        reported_value: Optional[float] = None,
        discrepancy_reason: Optional[str] = None,
        fmt: str = "json",
    ) -> Path:
        """
        计算并保存审计日志到文件。

        Args:
            output_path: 输出文件路径。
            reported_value: 报告中声称的值。
            discrepancy_reason: 偏差原因说明。
            fmt: 输出格式，"json" 或 "yaml"。

        Returns:
            保存的文件路径。
        """
        result = self.compute_final(
            reported_value=reported_value,
            discrepancy_reason=discrepancy_reason,
        )
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        if fmt.lower() == "yaml":
            try:
                import yaml

                with open(path, "w", encoding="utf-8") as f:
                    yaml.dump(result, f, allow_unicode=True, sort_keys=False)
            except ImportError:
                # 无yaml库时回退到json
                path = path.with_suffix(".json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
        else:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)

        return path


def _demo_macro_score() -> None:
    """MacroScore 8因子加权计算演示。"""
    log = CalculationAuditLog(
        CalculationMethod.MACRO_SCORE,
        meta={"stock": "000001.SZ", "date": "2026-05-22"},
    )
    log.record_step("GDP增速", 7.2, weight=0.20, formula="GDP同比") \
        .record_step("CPI/PPI剪刀差", 5.5, weight=0.15, formula="CPI-PPI") \
        .record_step("M2增速", 6.8, weight=0.15, formula="M2同比") \
        .record_step("利率环境", 8.0, weight=0.15, formula="10Y国债收益率") \
        .record_step("汇率趋势", 6.5, weight=0.10, formula="USDCNY趋势") \
        .record_step("政策支持力度", 7.5, weight=0.10, formula="政策宽松指数") \
        .record_step("海外市场联动", 6.0, weight=0.10, formula="标普500相关性") \
        .record_step("A股情绪指标", 7.0, weight=0.05, formula="成交额/M2")

    result = log.compute_final(reported_value=6.95)
    print("=" * 60)
    print("[演示] MacroScore 8因子加权计算")
    print("=" * 60)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print()


def _demo_target_price() -> None:
    """目标价加权计算演示。"""
    log = CalculationAuditLog(
        CalculationMethod.TARGET_PRICE,
        meta={"stock": "600519.SH", "date": "2026-05-22"},
    )
    log.record_step("PE估值法", 3.50, weight=0.40, formula="EPS=0.35, PE=10") \
        .record_step("PB估值法", 4.80, weight=0.30, formula="BVPS=4.0, PB=1.2") \
        .record_step("DCF估值法", 4.20, weight=0.30, formula="WACC=8%, g=2%")

    result = log.compute_final(reported_value=4.15)
    print("=" * 60)
    print("[演示] 目标价加权计算")
    print("=" * 60)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print()


def _demo_position_limit() -> None:
    """仓位限制推导演示。"""
    log = CalculationAuditLog(
        CalculationMethod.POSITION_LIMIT,
        meta={"stock": "000001.SZ", "date": "2026-05-22"},
    )
    log.record_step("宏观评分约束", 0.60, weight=0.30, formula="宏观评分/10") \
        .record_step("个股风险等级约束", 0.50, weight=0.30, formula="1-风险等级/10") \
        .record_step("流动性约束", 0.80, weight=0.20, formula="日均成交额/阈值") \
        .record_step("集中度约束", 0.70, weight=0.20, formula="1-行业集中度")

    result = log.compute_final()
    print("=" * 60)
    print("[演示] 仓位限制推导")
    print("=" * 60)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print()


def _demo_pb_roe() -> None:
    """PB-ROE估值演示。"""
    log = CalculationAuditLog(
        CalculationMethod.PB_ROE,
        meta={"stock": "000002.SZ", "date": "2026-05-22"},
    )
    log.record_step("当前PB", 1.20, formula="市值/净资产") \
        .record_step("预期ROE", 15.0, formula="净利润/净资产") \
        .record_step("行业合理PB-ROE斜率", 0.08, formula="行业回归系数")

    result = log.compute_final()
    print("=" * 60)
    print("[演示] PB-ROE估值")
    print("=" * 60)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print()


if __name__ == "__main__":
    _demo_macro_score()
    _demo_target_price()
    _demo_position_limit()
    _demo_pb_roe()
