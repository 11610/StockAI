"""TDD 测试：ValidationEngine 外部校验引擎"""
from stockai_v5.tests.test_framework import TestSuite
from stockai_v5.validation.engine import (
    ValidationEngine, ValidationStatus, ValidationResult
)


class TestValidationEngine(TestSuite):
    """ValidationEngine 单元测试"""

    def test_empty_validation_passes(self):
        """无 Schema、无规则时，校验默认通过"""
        engine = ValidationEngine()
        result = engine.validate("S1", {"direction": "bull"})
        assert result.status == ValidationStatus.PASS
        assert result.errors == []

    def test_schema_required_field_missing(self):
        """Schema 校验：必填字段缺失 → FAIL"""
        engine = ValidationEngine()
        engine.register_schema("S1", {"direction": str, "position_coeff": float})
        result = engine.validate("S1", {"direction": "bull"})
        assert result.status == ValidationStatus.FAIL
        assert any("position_coeff" in e for e in result.errors)

    def test_schema_type_mismatch(self):
        """Schema 校验：字段类型不匹配 → FAIL"""
        engine = ValidationEngine()
        engine.register_schema("S1", {"position_coeff": float})
        result = engine.validate("S1", {"position_coeff": "0.8"})
        assert result.status == ValidationStatus.FAIL
        assert any("float" in e and "str" in e for e in result.errors)

    def test_schema_valid_product(self):
        """Schema 校验：正确产物 → PASS"""
        engine = ValidationEngine()
        engine.register_schema("S1", {"direction": str, "position_coeff": float})
        result = engine.validate("S1", {"direction": "bull", "position_coeff": 0.8})
        assert result.status == ValidationStatus.PASS
        assert result.errors == []

    def test_custom_rule_fail(self):
        """自定义规则：返回错误信息 → FAIL"""
        engine = ValidationEngine()
        engine.register_rule("S1", lambda p: "invalid" if p.get("direction") not in ["bull", "bear", "neutral"] else None)
        result = engine.validate("S1", {"direction": "unknown"})
        assert result.status == ValidationStatus.FAIL
        assert any("invalid" in e for e in result.errors)

    def test_required_field_rule(self):
        """required_field 快捷规则"""
        engine = ValidationEngine()
        engine.register_rule("S3", ValidationEngine.required_field("stocks", "date"))
        result = engine.validate("S3", {"stocks": []})
        assert result.status == ValidationStatus.FAIL
        assert any("date" in e for e in result.errors)

    def test_numeric_range_rule(self):
        """numeric_range 快捷规则"""
        engine = ValidationEngine()
        engine.register_rule("S1", ValidationEngine.numeric_range("position_coeff", 0.0, 1.0))
        result = engine.validate("S1", {"position_coeff": 1.5})
        assert result.status == ValidationStatus.FAIL
        assert any("超出范围" in e for e in result.errors)

    def test_numeric_range_rule_pass(self):
        """numeric_range 快捷规则：值在范围内 → PASS"""
        engine = ValidationEngine()
        engine.register_rule("S1", ValidationEngine.numeric_range("position_coeff", 0.0, 1.0))
        result = engine.validate("S1", {"position_coeff": 0.8})
        assert result.status == ValidationStatus.PASS

    def test_list_min_size_rule(self):
        """list_min_size 快捷规则"""
        engine = ValidationEngine()
        engine.register_rule("S3", ValidationEngine.list_min_size("stocks", 1))
        result = engine.validate("S3", {"stocks": []})
        assert result.status == ValidationStatus.FAIL
        assert any("至少" in e for e in result.errors)

    def test_multiple_rules_accumulate_errors(self):
        """多个规则同时失败，错误信息累积"""
        engine = ValidationEngine()
        engine.register_schema("S1", {"position_coeff": float})
        engine.register_rule("S1", ValidationEngine.numeric_range("position_coeff", 0.0, 1.0))
        engine.register_rule("S1", ValidationEngine.required_field("direction"))
        result = engine.validate("S1", {"position_coeff": 1.5})
        assert result.status == ValidationStatus.FAIL
        assert len(result.errors) == 2  # position_coeff 范围错误 + direction 缺失

    def test_rule_exception_handled(self):
        """规则执行异常被捕获，不会崩溃"""
        engine = ValidationEngine()
        engine.register_rule("S1", lambda p: 1 / 0)  # 故意抛异常
        result = engine.validate("S1", {"direction": "bull"})
        assert result.status == ValidationStatus.FAIL
        assert any("规则执行异常" in e for e in result.errors)
