"""外部校验引擎 —— ValidationEngine

v5.1 核心设计：Judge Agent 与生产 Agent 物理隔离。
校验引擎不共享 Agent 的 conversation history 或 system prompt。
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Any, Optional, List, Callable
import json

from stockai_v5.orchestrator.state import ValidationStatus


@dataclass
class ValidationResult:
    status: ValidationStatus
    errors: List[str]
    warnings: List[str] = None
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []
        if self.metadata is None:
            self.metadata = {}


@dataclass
class AuditResult:
    status: ValidationStatus
    feedback: str = ""
    problem_stage: Optional[str] = None
    issues: List[str] = None

    def __post_init__(self):
        if self.issues is None:
            self.issues = []


class ValidationEngine:
    """
    独立外部校验引擎。

    职责：
    1. 规则校验（Schema、字段范围、必填项）—— L1
    2. Judge Agent 质量评估 —— L2/L3
    3. 不持有生产 Agent 的上下文，只接收产物 + 标准
    """

    def __init__(self, max_retries: int = 3):
        self.max_retries = max_retries
        self._rules: Dict[str, List[Callable]] = {}
        self._schemas: Dict[str, Dict[str, type]] = {}

    # ==== 规则注册 ====
    def register_schema(self, stage: str, schema: Dict[str, type]):
        """注册 Stage 产物的 Schema（字段名 -> 期望类型）"""
        self._schemas[stage] = schema

    def register_rule(self, stage: str, rule: Callable[[Dict], Optional[str]]):
        """注册自定义校验规则，返回 None 表示通过，否则返回错误信息"""
        self._rules.setdefault(stage, []).append(rule)

    # ==== 核心校验入口 ====
    def validate(self, stage: str, product: Dict[str, Any]) -> ValidationResult:
        """
        对 Stage 产物执行完整校验：
        1. Schema 校验（字段存在性和类型）
        2. 自定义规则校验
        """
        errors = []
        warnings = []

        # 1. Schema 校验
        schema_errors = self._check_schema(stage, product)
        errors.extend(schema_errors)

        # 2. 自定义规则校验
        if stage in self._rules:
            for rule in self._rules[stage]:
                try:
                    result = rule(product)
                    if result:
                        errors.append(result)
                except Exception as e:
                    errors.append(f"规则执行异常: {e}")

        status = ValidationStatus.PASS if not errors else ValidationStatus.FAIL
        return ValidationResult(
            status=status,
            errors=errors,
            warnings=warnings
        )

    def _check_schema(self, stage: str, product: Dict[str, Any]) -> List[str]:
        """检查产物是否符合注册的 Schema"""
        errors = []
        schema = self._schemas.get(stage)
        if not schema:
            return errors

        for field_name, expected_type in schema.items():
            if field_name not in product:
                errors.append(f"缺少必填字段: {field_name}")
                continue
            value = product[field_name]
            if value is not None and not isinstance(value, expected_type):
                errors.append(
                    f"字段 {field_name} 类型错误: 期望 {expected_type.__name__}, "
                    f"实际 {type(value).__name__}"
                )
        return errors

    # ==== 快捷方法：构建常用规则 ====
    @staticmethod
    def required_field(*field_names: str) -> Callable[[Dict], Optional[str]]:
        """生成'必填字段'校验规则"""
        def rule(product: Dict) -> Optional[str]:
            missing = [f for f in field_names if f not in product or product[f] is None]
            if missing:
                return f"缺少必填字段: {', '.join(missing)}"
            return None
        return rule

    @staticmethod
    def numeric_range(field: str, min_val: float, max_val: float) -> Callable[[Dict], Optional[str]]:
        """生成'数值范围'校验规则"""
        def rule(product: Dict) -> Optional[str]:
            val = product.get(field)
            if val is None:
                return None  # 由 required_field 处理
            if not isinstance(val, (int, float)):
                return f"字段 {field} 必须是数值"
            if not (min_val <= val <= max_val):
                return f"字段 {field} 超出范围 [{min_val}, {max_val}]: {val}"
            return None
        return rule

    @staticmethod
    def build_default() -> "ValidationEngine":
        """构建带默认 Schema 注册的校验引擎"""
        from stockai_v5.config import get_config
        cfg = get_config().validation
        engine = ValidationEngine()
        for stage, schema in cfg.schemas.items():
            engine.register_schema(stage, schema)
        return engine

    @staticmethod
    def list_min_size(field: str, min_size: int) -> Callable[[Dict], Optional[str]]:
        """生成'列表最小长度'校验规则"""
        def rule(product: Dict) -> Optional[str]:
            val = product.get(field)
            if val is None:
                return None
            if not isinstance(val, list):
                return f"字段 {field} 必须是列表"
            if len(val) < min_size:
                return f"字段 {field} 至少需要 {min_size} 项，实际 {len(val)}"
            return None
        return rule
