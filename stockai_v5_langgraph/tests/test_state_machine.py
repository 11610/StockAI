"""
测试 LangGraph 状态机核心逻辑
"""

import pytest
from orchestrator.state import create_initial_state, PipelineState, STAGE_ORDER, get_next_stage
from orchestrator.schemas import S1MacroProduct, S3StockProduct
from validation.engine import ValidationEngine


class TestStateDefinition:
    """测试状态定义"""

    def test_create_initial_state(self):
        state = create_initial_state("test-123", "2026-05-29")
        assert state["pipeline_id"] == "test-123"
        assert state["date"] == "2026-05-29"
        assert state["current_stage"] == "init"
        assert state["status"] == "pending"

    def test_stage_order(self):
        assert STAGE_ORDER == ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]

    def test_get_next_stage(self):
        assert get_next_stage("S1") == "S2"
        assert get_next_stage("S3") == "S4"
        assert get_next_stage("S7") == "S5"
        assert get_next_stage("S8") is None


class TestValidationEngine:
    """测试校验引擎"""

    @pytest.fixture
    def engine(self):
        return ValidationEngine()

    @pytest.fixture
    def state(self):
        return create_initial_state("test", "2026-05-29")

    def test_s1_schema_validation_pass(self, engine, state):
        product = {
            "direction": "bullish",
            "position_coeff": 0.7,
            "macro_score": 75,
            "core_conclusion": "测试结论",
            "date": "2026-05-29",
            "stage": "S1",
        }
        result = engine._check_rules(product, "S1")
        assert result["pass"] is True
        assert len(result["errors"]) == 0

    def test_s1_missing_required_field(self, engine, state):
        product = {
            "direction": "bullish",
            "position_coeff": 0.7,
            # 缺少 macro_score, core_conclusion
        }
        result = engine._check_rules(product, "S1")
        assert result["pass"] is False
        assert any("macro_score" in e for e in result["errors"])

    def test_s1_invalid_direction(self, engine, state):
        product = {
            "direction": "unknown",
            "position_coeff": 0.7,
            "macro_score": 75,
            "core_conclusion": "测试",
            "date": "2026-05-29",
            "stage": "S1",
        }
        result = engine._check_rules(product, "S1")
        assert result["pass"] is False
        assert any("direction" in e for e in result["errors"])

    def test_s3_pe_range_warning(self, engine, state):
        product = {
            "stocks": [
                {"code": "600519", "name": "茅台", "pe": 100, "pb": 8, "sector": "消费", "rating": "hold", "analysis": "PE偏高"}
            ],
            "count": 1,
            "date": "2026-05-29",
            "stage": "S3",
        }
        result = engine._check_rules(product, "S3")
        assert result["pass"] is True  # 警告不影响通过
        assert len(result["warnings"]) > 0
        assert any("PE" in w for w in result["warnings"])

    def test_s3_debt_ratio_warning(self, engine, state):
        product = {
            "stocks": [
                {"code": "000001", "name": "平安银行", "pe": 5, "pb": 0.8, "debt_ratio": 85, "sector": "金融", "rating": "hold", "analysis": "负债率高"}
            ],
            "count": 1,
            "date": "2026-05-29",
            "stage": "S3",
        }
        result = engine._check_rules(product, "S3")
        assert result["pass"] is True
        assert any("负债率" in w for w in result["warnings"])


class TestSchemaValidation:
    """测试 Pydantic Schema"""

    def test_s1_macro_product_valid(self):
        product = S1MacroProduct(
            direction="bullish",
            position_coeff=0.7,
            macro_score=75,
            core_conclusion="测试",
            date="2026-05-29",
        )
        assert product.direction == "bullish"
        assert product.position_coeff == 0.7

    def test_s1_position_coeff_range(self):
        with pytest.raises(Exception):
            S1MacroProduct(
                direction="bullish",
                position_coeff=1.5,  # 超出范围
                macro_score=75,
                core_conclusion="测试",
                date="2026-05-29",
            )

    def test_s3_stock_analysis_valid(self):
        stock = S3StockProduct(
            stocks=[{
                "code": "600519",
                "name": "贵州茅台",
                "sector": "消费",
                "pe": 28.5,
                "pb": 8.2,
                "debt_ratio": 15,
                "analysis": "测试",
                "rating": "buy",
            }],
            count=1,
            date="2026-05-29",
        )
        assert len(stock.stocks) == 1
        assert stock.stocks[0].pe == 28.5
