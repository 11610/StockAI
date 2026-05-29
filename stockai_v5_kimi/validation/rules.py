"""
规则校验 —— Level 1 确定性校验。
Schema、字段、范围校验，纯 Python，无 LLM。
"""
from typing import Dict, List, Any
from pydantic import BaseModel, Field


class S1Product(BaseModel):
    """S1 宏观分析产物 Schema"""
    direction: str = Field(..., description="宏观方向: bull/bear/neutral")
    position_coeff: float = Field(..., ge=0, le=1, description="仓位系数 0-1")
    macro_score: int = Field(..., ge=0, le=100, description="宏观评分 0-100")
    core_conclusion: str = Field(..., description="核心结论")
    key_indicators: List[Dict[str, Any]] = Field(default_factory=list)


class S2Product(BaseModel):
    """S2 板块分析产物 Schema"""
    top_sectors: List[str] = Field(..., description="推荐板块列表")
    sector_scores: Dict[str, int] = Field(default_factory=dict, description="板块评分")
    candidates: List[Dict[str, Any]] = Field(default_factory=list, description="候选个股")


class S3Product(BaseModel):
    """S3 个股筛选产物 Schema"""
    stocks: List[Dict[str, Any]] = Field(..., description="入选股票列表")
    count: int = Field(..., ge=0, description="入选数量")


class S4Product(BaseModel):
    """S4 计算验算产物 Schema"""
    calc_passed: bool = Field(..., description="计算是否通过")
    target_prices: Dict[str, float] = Field(default_factory=dict, description="目标价")
    formulas: Dict[str, str] = Field(default_factory=dict, description="使用的公式")


class S7Product(BaseModel):
    """S7 回测验证产物 Schema"""
    backtest_passed: bool = Field(..., description="回测是否通过")
    backtest_result: Dict[str, Any] = Field(default_factory=dict)
    model_params: Dict[str, Any] = Field(default_factory=dict)
    optimization_suggestions: Dict[str, Any] = Field(default_factory=dict)


# 各 Stage 产物 Schema 映射
PRODUCT_SCHEMAS: Dict[str, Any] = {
    "S1": S1Product,
    "S2": S2Product,
    "S3": S3Product,
    "S4": S4Product,
    "S7": S7Product,
}

# 各 Stage 必填字段
REQUIRED_FIELDS: Dict[str, List[str]] = {
    "S1": ["direction", "position_coeff", "macro_score", "core_conclusion"],
    "S2": ["top_sectors"],
    "S3": ["stocks", "count"],
    "S4": ["calc_passed"],
    "S6": ["audit_result"],
    "S7": ["backtest_passed"],
    "S8": ["report"],
}


class RulesValidator:
    """Level 1: 确定性规则校验器"""

    def validate(self, product: Any, stage: str) -> dict:
        """
        执行规则校验。
        返回 {"pass": bool, "errors": [...], "warnings": [...]}
        """
        errors = []
        warnings = []

        # Schema 校验
        schema = PRODUCT_SCHEMAS.get(stage)
        if schema and isinstance(product, dict):
            try:
                schema.model_validate(product)
            except Exception as e:
                errors.append(f"Schema 校验失败: {e}")

        # 字段存在性校验
        required = REQUIRED_FIELDS.get(stage, [])
        for field in required:
            if field not in product or product[field] is None:
                errors.append(f"缺少必填字段: {field}")

        # 范围校验（针对数值字段）
        if stage == "S3" and isinstance(product, dict) and "stocks" in product:
            for stock in product["stocks"]:
                pe = stock.get("pe")
                if pe is not None and (pe < 0 or pe > 80):
                    warnings.append(f"{stock.get('code')} PE={pe} 超出常规范围")

        return {
            "pass": len(errors) == 0,
            "errors": errors,
            "warnings": warnings
        }
