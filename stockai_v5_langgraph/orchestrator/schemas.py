"""
StockAI v5 - Pydantic Schemas
产物 Schema 定义，用于数据验证和 API 请求/响应
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from datetime import date as date_type


# ====== API 请求/响应 Schema ======

class PipelineRequest(BaseModel):
    """触发流水线请求"""
    date: str = Field(..., description="分析日期，格式 YYYY-MM-DD")
    config: Optional[Dict[str, Any]] = Field(default_factory=dict, description="流水线配置")
    yolo_mode: bool = Field(default=False, description="是否跳过校验（调试用）")


class PipelineResponse(BaseModel):
    """流水线创建响应"""
    pipeline_id: str
    status: str
    message: str = "Pipeline queued"


class PipelineStatusResponse(BaseModel):
    """流水线状态查询响应"""
    pipeline_id: str
    current_stage: str
    current_phase: str
    status: str
    completed: bool
    retry_counts: Dict[str, int]
    gate_summary: List[dict]


class InterventionRequest(BaseModel):
    """人工干预请求"""
    decision: str = Field(..., pattern="^(continue|abort|override)$")
    comment: Optional[str] = None
    modified_product: Optional[Dict[str, Any]] = None


class EvalReportResponse(BaseModel):
    """Eval 评测报告响应"""
    pipeline_id: str
    total_score: float
    dimensions: Dict[str, float]
    issues: List[str]
    trajectory_quality: str


# ====== Stage 产物 Schema ======

class S1MacroProduct(BaseModel):
    """S1 宏观分析产物"""
    stage: str = "S1"
    date: str
    direction: str = Field(..., description="市场方向: bullish/bearish/neutral")
    position_coeff: float = Field(..., ge=0, le=1, description="仓位系数 0-1")
    macro_score: float = Field(..., ge=0, le=100, description="宏观评分 0-100")
    core_conclusion: str = Field(..., description="核心结论摘要")
    key_indicators: Dict[str, Any] = Field(default_factory=dict, description="关键指标")
    risks: List[str] = Field(default_factory=list, description="风险点")
    data_sources: List[str] = Field(default_factory=list, description="数据来源")
    verify_level: str = "L1"


class S2SectorProduct(BaseModel):
    """S2 板块分析产物"""
    stage: str = "S2"
    date: str
    top_sectors: List[str] = Field(..., description="推荐板块列表")
    sector_scores: Dict[str, float] = Field(default_factory=dict, description="板块评分")
    sector_analysis: Dict[str, str] = Field(default_factory=dict, description="板块分析详情")
    candidates: List[Dict[str, Any]] = Field(default_factory=list, description="候选股票池")
    verify_level: str = "L1"


class StockAnalysis(BaseModel):
    """单只股票分析结果"""
    code: str
    name: str
    sector: str
    pe: Optional[float] = Field(None, ge=0, le=200)
    pb: Optional[float] = Field(None, ge=0, le=50)
    debt_ratio: Optional[float] = Field(None, ge=0, le=100)
    analysis: str
    rating: str = Field(..., pattern="^(strong_buy|buy|hold|sell|strong_sell)$")
    target_price: Optional[float] = None
    risk_flags: List[str] = Field(default_factory=list)
    verify_level: str = "L1"


class S3StockProduct(BaseModel):
    """S3 个股筛选产物"""
    stage: str = "S3"
    date: str
    stocks: List[StockAnalysis] = Field(..., description="入选股票列表")
    count: int
    selection_logic: str = Field(default="", description="选股逻辑说明")
    verify_level: str = "L1"


class S4CalcProduct(BaseModel):
    """S4 计算验算产物"""
    stage: str = "S4"
    date: str
    calc_results: Dict[str, Any] = Field(default_factory=dict, description="计算结果")
    formulas: Dict[str, str] = Field(default_factory=dict, description="使用的公式")
    target_prices: Dict[str, float] = Field(default_factory=dict, description="目标价计算")
    calc_passed: bool = True
    verify_level: str = "L1"


class S5ReviewProduct(BaseModel):
    """S5 总审核产物"""
    stage: str = "S5"
    date: str
    audit_passed: bool
    cross_stage_consistent: bool
    issues: List[str] = Field(default_factory=list)
    problem_stage: Optional[str] = None
    feedback: str = ""
    score: float = Field(0, ge=0, le=100)


class S6FreshContextProduct(BaseModel):
    """S6 Fresh Context 审计产物"""
    stage: str = "S6"
    date: str
    audit_result: str
    issues_found: List[str] = Field(default_factory=list)
    audit_kit: Dict[str, Any] = Field(default_factory=dict)
    verify_level: str = "L1"


class S7BacktestProduct(BaseModel):
    """S7 回测验证产物"""
    stage: str = "S7"
    date: str
    backtest_result: Dict[str, Any] = Field(default_factory=dict)
    backtest_passed: bool
    model_params: Dict[str, Any] = Field(default_factory=dict)
    optimization_suggestions: Dict[str, Any] = Field(default_factory=dict)
    t1_validation: Dict[str, Any] = Field(default_factory=dict)
    verify_level: str = "L1"


class S8ReportProduct(BaseModel):
    """S8 报告整合产物"""
    stage: str = "S8"
    date: str
    report_path: str
    report_summary: str
    sections: List[str] = Field(default_factory=list)
    final_stocks: List[str] = Field(default_factory=list)


# 产物 Schema 映射
PRODUCT_SCHEMAS = {
    "S1": S1MacroProduct,
    "S2": S2SectorProduct,
    "S3": S3StockProduct,
    "S4": S4CalcProduct,
    "S5": S5ReviewProduct,
    "S6": S6FreshContextProduct,
    "S7": S7BacktestProduct,
    "S8": S8ReportProduct,
}

# 必填字段映射
REQUIRED_FIELDS = {
    "S1": ["direction", "position_coeff", "macro_score", "core_conclusion"],
    "S2": ["top_sectors", "candidates"],
    "S3": ["stocks", "count"],
    "S4": ["calc_results", "calc_passed"],
    "S5": ["audit_passed", "cross_stage_consistent"],
    "S6": ["audit_result", "issues_found"],
    "S7": ["backtest_passed", "backtest_result"],
    "S8": ["report_path", "report_summary"],
}

# 数值范围校验规则
NUMERIC_RULES = {
    "S1": {
        "position_coeff": (0, 1),
        "macro_score": (0, 100),
    },
    "S3": {
        "pe": (0, 80),
        "pb": (0.5, 10),
        "debt_ratio": (0, 70),
    },
}
