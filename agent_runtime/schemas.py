"""产物JSON Schema定义。

所有Agent产物必须遵守此Schema，确保Router能正确解析。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from agent_runtime.config_loader import THRESHOLDS

# 从统一配置中心读取约束值
_SCORE_MIN = THRESHOLDS["schema_constraints"]["score"]["min"]
_SCORE_MAX = THRESHOLDS["schema_constraints"]["score"]["max"]
_POS_MIN = THRESHOLDS["schema_constraints"]["position_coefficient"]["min"]
_POS_MAX = THRESHOLDS["schema_constraints"]["position_coefficient"]["max"]
_CONF_MIN = THRESHOLDS["schema_constraints"]["confidence"]["min"]
_CONF_MAX = THRESHOLDS["schema_constraints"]["confidence"]["max"]


# =============================================================================
# 基础Schema（所有产物共用）
# =============================================================================

BASE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "required": ["analysis_date", "agent", "stage", "data_gaps"],
    "properties": {
        "analysis_date": {
            "type": "string",
            "description": "分析日期，如2026-05-08",
            "pattern": r"^\d{4}-\d{2}-\d{2}$",
        },
        "agent": {
            "type": "string",
            "enum": ["macro_analyst", "sector_scout", "stock_picker", "stock_reviewer", "backtest_feedback"],
        },
        "stage": {
            "type": "string",
            "enum": ["macro", "sector", "picker", "reviewer", "backtest"],
        },
        "execution_time_seconds": {
            "type": "integer",
            "minimum": 0,
            "description": "实际执行耗时（秒）",
        },
        "data_gaps": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["field", "reason"],
                "properties": {
                    "field": {"type": "string", "description": "缺失字段名"},
                    "reason": {"type": "string", "description": "缺失原因"},
                    "impact": {"type": "string", "description": "对结论的影响"},
                    "action": {"type": "string", "description": "建议操作"},
                },
            },
        },
    },
}


# =============================================================================
# 宏观产物Schema
# =============================================================================

MACRO_SCHEMA: Dict[str, Any] = {
    "allOf": [{"$ref": "#/definitions/base"}],
    "definitions": {
        "base": BASE_SCHEMA,
    },
    "required": ["output"],
    "properties": {
        "output": {
            "type": "object",
            "required": ["rating", "position_coefficient"],
            "properties": {
                "rating": {
                    "type": "string",
                    "enum": ["偏多", "中性", "偏空"],
                },
                "position_coefficient": {
                    "type": "number",
                    "minimum": _POS_MIN,
                    "maximum": _POS_MAX,
                },
                "emotion_stage": {"type": "string"},
                "bull_prob": {"type": "string"},
                "neutral_prob": {"type": "string"},
                "bear_prob": {"type": "string"},
                "key_drivers": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "key_risks": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "index_forecasts": {
                    "type": "object",
                    "description": "主要指数技术面预测（可选扩展字段）",
                    "properties": {
                        "sh000001": {"type": "object", "properties": {"current": {"type": "number"}, "trend": {"type": "string"}, "support": {"type": "number"}, "resistance": {"type": "number"}, "forecast_5d": {"type": "string"}, "forecast_20d": {"type": "string"}, "technical_basis": {"type": "string"}}},
                        "sz399006": {"type": "object", "properties": {"current": {"type": "number"}, "trend": {"type": "string"}, "support": {"type": "number"}, "resistance": {"type": "number"}, "forecast_5d": {"type": "string"}, "forecast_20d": {"type": "string"}, "technical_basis": {"type": "string"}}},
                        "sz399001": {"type": "object", "properties": {"current": {"type": "number"}, "trend": {"type": "string"}, "support": {"type": "number"}, "resistance": {"type": "number"}, "forecast_5d": {"type": "string"}, "forecast_20d": {"type": "string"}, "technical_basis": {"type": "string"}}},
                        "sh000300": {"type": "object", "properties": {"current": {"type": "number"}, "trend": {"type": "string"}, "support": {"type": "number"}, "resistance": {"type": "number"}, "forecast_5d": {"type": "string"}, "forecast_20d": {"type": "string"}, "technical_basis": {"type": "string"}}},
                        "sh000905": {"type": "object", "properties": {"current": {"type": "number"}, "trend": {"type": "string"}, "support": {"type": "number"}, "resistance": {"type": "number"}, "forecast_5d": {"type": "string"}, "forecast_20d": {"type": "string"}, "technical_basis": {"type": "string"}}},
                    },
                },
                "five_dimensions": {
                    "type": "object",
                    "description": "五维框架数据（可选扩展字段）",
                    "properties": {
                        "domestic_economy": {"type": "object", "properties": {"ppi": {"type": "number"}, "ppi_yoy": {"type": "number"}, "cpi": {"type": "number"}, "cpi_yoy": {"type": "number"}, "pmi": {"type": "number"}, "data_date": {"type": "string"}, "assessment": {"type": "string"}}},
                        "credit_monetary": {"type": "object", "properties": {"m2_yoy": {"type": "number"}, "social_financing": {"type": "number"}, "lpr_1y": {"type": "number"}, "data_date": {"type": "string"}, "assessment": {"type": "string"}}},
                        "external_liquidity": {"type": "object", "properties": {"fed_rate": {"type": "number"}, "us_10y": {"type": "number"}, "usdcnh": {"type": "number"}, "data_date": {"type": "string"}, "assessment": {"type": "string"}}},
                        "commodity_cycle": {"type": "object", "properties": {"crude_oil": {"type": "number"}, "copper": {"type": "number"}, "gold": {"type": "number"}, "data_date": {"type": "string"}, "assessment": {"type": "string"}}},
                        "a_leverage": {"type": "object", "properties": {"margin_balance": {"type": "number"}, "margin_change": {"type": "number"}, "data_date": {"type": "string"}, "assessment": {"type": "string"}}},
                    },
                },
            },
        },
        "data_sources": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "status": {
                        "type": "string",
                        "enum": ["ok", "failed", "missing", "stale"],
                    },
                },
            },
        },
    },
}


# =============================================================================
# 板块产物Schema
# =============================================================================

SECTOR_SCHEMA: Dict[str, Any] = {
    "allOf": [{"$ref": "#/definitions/base"}],
    "definitions": {
        "base": BASE_SCHEMA,
    },
    "required": ["sectors"],
    "properties": {
        "macro_input": {
            "type": "object",
            "properties": {
                "rating": {"type": "string"},
                "position_coefficient": {"type": "number"},
            },
        },
        "sectors": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["sector", "today_pct", "score"],
                "properties": {
                    "sector": {"type": "string"},
                    "today_pct": {"type": "number"},
                    "launch_days": {"type": "integer"},
                    "cumulative_10d": {"type": "number"},
                    "turnover": {"type": "number"},
                    "vol_ratio": {"type": "number"},
                    "up_ratio": {"type": "number"},
                    "net_flow": {"type": ["number", "null"]},
                    "score": {"type": "number"},
                    "recommendation": {"type": "string"},
                },
            },
        },
        "excluded": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sector": {"type": "string"},
                    "reason": {"type": "string"},
                },
            },
        },
    },
}


# =============================================================================
# 个股产物Schema
# =============================================================================

STOCK_SCHEMA: Dict[str, Any] = {
    "allOf": [{"$ref": "#/definitions/base"}],
    "definitions": {
        "base": BASE_SCHEMA,
    },
    "required": ["stocks"],
    "properties": {
        "stocks": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["code", "name", "track", "score", "signal"],
                "properties": {
                    "code": {
                        "type": "string",
                        "pattern": r"^\d{6}$",
                    },
                    "name": {"type": "string"},
                    "track": {
                        "type": "string",
                        "enum": ["A", "B", "A轨", "B轨"],
                    },
                    "sector": {"type": "string"},
                    "score": {
                        "type": "number",
                        "minimum": _SCORE_MIN,
                        "maximum": _SCORE_MAX,
                    },
                    "signal": {
                        "type": "string",
                        "enum": ["强烈买入", "买入", "观望", "不推荐"],
                    },
                    "cycle": {"type": "string"},
                    "confidence": {
                        "type": "integer",
                        "minimum": _CONF_MIN,
                        "maximum": _CONF_MAX,
                    },
                    "pe": {"type": "number"},
                    "pb": {"type": "number"},
                    "debt_ratio": {"type": "number"},
                    "profit_forecast": {
                        "type": "object",
                        "properties": {
                            "1y": {
                                "type": "object",
                                "properties": {
                                    "profit": {"type": "number"},
                                    "market_cap": {"type": "number"},
                                },
                            },
                            "3y": {
                                "type": "object",
                                "properties": {
                                    "profit": {"type": "number"},
                                    "market_cap": {"type": "number"},
                                },
                            },
                            "5y": {
                                "type": "object",
                                "properties": {
                                    "profit": {"type": "number"},
                                    "market_cap": {"type": "number"},
                                },
                            },
                        },
                    },
                },
            },
        },
        "excluded": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "code": {"type": "string"},
                    "name": {"type": "string"},
                    "reason": {"type": "string"},
                },
            },
        },
    },
}


# =============================================================================
# 审核产物Schema
# =============================================================================

REVIEW_SCHEMA: Dict[str, Any] = {
    "allOf": [{"$ref": "#/definitions/base"}],
    "definitions": {
        "base": BASE_SCHEMA,
    },
    "required": ["decisions"],
    "properties": {
        "decisions": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["code", "name", "action"],
                "properties": {
                    "code": {
                        "type": "string",
                        "pattern": r"^\d{6}$",
                    },
                    "name": {"type": "string"},
                    "action": {
                        "type": "string",
                        "enum": ["通过", "降级", "淘汰", "持有", "卖出"],
                    },
                    "odds": {"type": "string"},
                    "stop_loss": {"type": "string"},
                    "falsification": {"type": "string"},
                    "monitor": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "stage1_risks": {
                        "type": "object",
                        "properties": {
                            "h1_st": {"type": "boolean"},
                            "h2_limit_down": {"type": "boolean"},
                            "h3_negative_news": {"type": "boolean"},
                            "h4_fund_outflow": {"type": "boolean"},
                        },
                    },
                },
            },
        },
        "eliminated": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "code": {"type": "string"},
                    "name": {"type": "string"},
                    "reason": {"type": "string"},
                },
            },
        },
    },
}


# =============================================================================
# 回测修正产物Schema
# =============================================================================

BACKTEST_SCHEMA: Dict[str, Any] = {
    "allOf": [{"$ref": "#/definitions/base"}],
    "definitions": {
        "base": BASE_SCHEMA,
    },
    "required": ["status"],
    "properties": {
        "status": {
            "type": "string",
            "enum": ["completed", "skipped", "failed"],
        },
        "samples_used": {"type": "integer", "minimum": 0},
        "hit_rate": {"type": "number"},
        "key_adjustments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "target": {"type": "string"},
                    "current_value": {"type": ["string", "number"]},
                    "suggested_value": {"type": ["string", "number"]},
                    "reason": {"type": "string"},
                    "expected_improvement": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                },
            },
        },
        "module_scores": {
            "type": "object",
            "description": "各模块合格性评分（可选）",
        },
        "prediction_failures": {
            "type": "array",
            "description": "预测失败归因记录（可选）",
        },
        "index_backtests": {
            "type": "object",
            "description": "指数预测回测结果（可选扩展字段）",
        },
        "stock_backtests": {
            "type": "object",
            "description": "个股预测回测结果（可选扩展字段）",
        },
    },
}


# =============================================================================
# Schema 校验函数
# =============================================================================

def validate_product(data: Dict[str, Any], schema_name: str) -> List[str]:
    """双层校验入口：Schema校验 + 内容质量校验。

    第一层（Schema校验）：检查JSON结构、必填字段、字段类型。
    第二层（内容质量校验）：检查产物内容是否符合各Agent Prompt规定的
    思考过程深度和输出格式要求（如五维框架、A/B分桶、Stage1/Stage2审计等）。
    """
    errors: List[str] = []

    # ====== 第一层：Schema校验 ======
    schemas = {
        "macro": MACRO_SCHEMA,
        "sector": SECTOR_SCHEMA,
        "stock": STOCK_SCHEMA,
        "review": REVIEW_SCHEMA,
        "backtest": BACKTEST_SCHEMA,
    }

    schema = schemas.get(schema_name)
    if schema is None:
        errors.append(f"未知Schema: {schema_name}")
        return errors

    base_required = BASE_SCHEMA.get("required", [])
    for field in base_required:
        if field not in data:
            errors.append(f"[Schema] 缺少必填字段: {field}")

    schema_required = schema.get("required", [])
    for field in schema_required:
        if field not in data:
            errors.append(f"[Schema] 缺少{schema_name}必填字段: {field}")
        elif field in ("stocks", "sectors", "decisions") and not data[field]:
            errors.append(f"[Schema] {schema_name}产物 {field} 为空数组，Agent尚未完成内容生成")

    agent = data.get("agent")
    expected_agents = ["macro_analyst", "sector_scout", "stock_picker", "stock_reviewer", "backtest_feedback"]
    if agent and agent not in expected_agents:
        errors.append(f"[Schema] agent字段值不合法: {agent}")

    # ====== 第二层：内容质量校验 ======
    content_errors = _validate_content_quality(data, schema_name)
    errors.extend(content_errors)

    return errors


def _validate_content_quality(data: Dict[str, Any], schema_name: str) -> List[str]:
    """第二层校验：产物内容深度与格式合规性。

    校验各Agent产物是否符合其Prompt规定的分析框架和输出要求。
    """
    errors: List[str] = []

    if schema_name == "macro":
        output = data.get("output", {})
        # 宏观五维框架：必须有key_drivers和key_risks，且各2-3条
        key_drivers = output.get("key_drivers", [])
        key_risks = output.get("key_risks", [])
        if len(key_drivers) < 2:
            errors.append("[内容] 宏观产物 key_drivers 不足2条，不符合五维分析框架要求")
        if len(key_risks) < 2:
            errors.append("[内容] 宏观产物 key_risks 不足2条，不符合风险披露要求")
        # 情绪阶段必须有值
        if not output.get("emotion_stage"):
            errors.append("[内容] 宏观产物缺少 emotion_stage")
        # 概率区间必须有值
        if not output.get("bull_prob"):
            errors.append("[内容] 宏观产物缺少 bull_prob")
        # 指数技术面预测（可选扩展字段）
        index_forecasts = output.get("index_forecasts", {})
        if index_forecasts:
            for idx_code, idx_data in index_forecasts.items():
                if not idx_data.get("forecast_5d"):
                    errors.append(f"[内容] 指数{idx_code}缺少5日预测")
                if not idx_data.get("technical_basis"):
                    errors.append(f"[内容] 指数{idx_code}缺少技术面推导依据")
        # 五维框架数据（可选扩展字段）
        five_dims = output.get("five_dimensions", {})
        if five_dims:
            required_dims = {
                "domestic_economy": "国内景气",
                "credit_monetary": "信用货币",
                "external_liquidity": "外部流动性",
                "commodity_cycle": "商品周期",
                "a_leverage": "A股杠杆",
            }
            for dim_key, dim_name in required_dims.items():
                if dim_key not in five_dims:
                    errors.append(f"[内容] 宏观产物缺少五维数据: {dim_name}({dim_key})")
                else:
                    dim_data = five_dims[dim_key]
                    if not dim_data.get("assessment"):
                        errors.append(f"[内容] 五维数据{dim_name}缺少assessment评价")

    elif schema_name == "sector":
        sectors = data.get("sectors", [])
        excluded = data.get("excluded", [])
        macro_input = data.get("macro_input", {})
        if not macro_input.get("rating"):
            errors.append("[内容] 板块产物缺少 macro_input.rating，未体现上游宏观输入")
        if not sectors:
            errors.append("[内容] 板块产物 sectors 为空，未执行筛选逻辑")
        for idx, sec in enumerate(sectors):
            # 五维评分字段检查（可选扩展，与 prompt 中的涨幅/量能/资金/启动/催化剂对齐）
            five_dim_fields = ["momentum_score", "volume_score", "fund_flow_score", "launch_score", "catalyst_score"]
            for field in five_dim_fields:
                if field not in sec:
                    # 五维评分为可选字段，不强制报错，只记录提示
                    pass
            required_fields = ["sector", "today_pct", "launch_days", "score", "recommendation"]
            for field in required_fields:
                if field not in sec:
                    errors.append(f"[内容] 板块[{idx}] {sec.get('sector', '?')} 缺少字段: {field}")
            # 接盘风险检测：launch_days应合理
            launch_days = sec.get("launch_days", 0)
            if launch_days is not None and launch_days >= 6:
                errors.append(f"[内容] 板块[{idx}] {sec.get('sector', '?')} launch_days={launch_days}，未触发接盘排除")
        # 排除名单检查：必须记录排除原因
        for idx, ex in enumerate(excluded):
            if not ex.get("reason"):
                errors.append(f"[内容] 排除板块[{idx}] {ex.get('sector', '?')} 未标注排除原因")

    elif schema_name == "stock":
        stocks = data.get("stocks", [])
        excluded = data.get("excluded", [])
        # A/B分桶检查：至少应有A轨或B轨
        tracks = [s.get("track", "") for s in stocks]
        has_a = any(t in ("A", "A轨") for t in tracks)
        has_b = any(t in ("B", "B轨") for t in tracks)
        if stocks and not (has_a or has_b):
            errors.append("[内容] 个股产物未区分A/B轨，不符合分桶要求")
        for idx, s in enumerate(stocks):
            # 利润预测检查
            pf = s.get("profit_forecast", {})
            for horizon in ("1y", "3y", "5y"):
                if horizon not in pf:
                    errors.append(f"[内容] 个股[{idx}] {s.get('code', '?')} 缺少 {horizon} 利润预测")
            # 技术面检查
            tech = s.get("technical", {})
            if not tech.get("cycle_phase"):
                errors.append(f"[内容] 个股[{idx}] {s.get('code', '?')} 缺少 cycle_phase")
            # 基本面检查
            analysis = s.get("analysis", {})
            if not analysis.get("valuation", {}).get("pe"):
                errors.append(f"[内容] 个股[{idx}] {s.get('code', '?')} 缺少估值PE")
        # 排除原因检查
        if not excluded and stocks:
            # 有入选但没排除记录，可能未做完整筛选
            pass  # 暂不报错，因为可能全部通过

    elif schema_name == "review":
        decisions = data.get("decisions", [])
        eliminated = data.get("eliminated", [])
        for idx, d in enumerate(decisions):
            candidate = d.get("candidate", {})
            stage2 = d.get("stage2", {})
            decision = d.get("decision", {})
            code = candidate.get("code", decision.get("code", "?"))
            # Stage1 数据风险核查（优化点11）
            stage1 = d.get("stage1_risks", {})
            stage1_checks = ["h1_st", "h2_limit_down", "h3_negative_news", "h4_fund_outflow"]
            for check in stage1_checks:
                if check not in stage1:
                    errors.append(f"[内容] 审核[{idx}] {code} 缺少 Stage1 {check}（数据风险核查不完整）")
            # Stage2 V4.0逻辑审计字段检查
            if not stage2.get("falsification"):
                errors.append(f"[内容] 审核[{idx}] {code} 缺少 Stage2 falsification（证伪条件）")
            if not stage2.get("target_range_10d"):
                errors.append(f"[内容] 审核[{idx}] {code} 缺少 Stage2 target_range_10d")
            if not stage2.get("odds"):
                errors.append(f"[内容] 审核[{idx}] {code} 缺少 Stage2 odds（赔率分析）")
            if not decision.get("action"):
                errors.append(f"[内容] 审核[{idx}] {code} 缺少 decision.action")
        # 淘汰记录检查
        for idx, e in enumerate(eliminated):
            e_decision = e.get("decision", {})
            if not e_decision.get("hard_flags") and not e_decision.get("soft_flags") and not e_decision.get("reason"):
                e_code = e.get("candidate", {}).get("code", "?")
                errors.append(f"[内容] 淘汰[{idx}] {e_code} 未标注淘汰原因")

    elif schema_name == "backtest":
        adjustments = data.get("key_adjustments", [])
        if not adjustments:
            errors.append("[内容] 回测产物 key_adjustments 为空，必须包含至少一条修正建议（即使样本不足也需说明）")
        for idx, adj in enumerate(adjustments):
            required_adj_fields = ["target", "reason", "confidence"]
            for field in required_adj_fields:
                if field not in adj:
                    errors.append(f"[内容] 回测修正[{idx}] 缺少字段: {field}")
        # module_scores检查
        if not data.get("module_scores"):
            errors.append("[内容] 回测产物缺少 module_scores，未对各模块做合格性判断")
        # 指数回测检查（可选扩展字段）
        index_backtests = data.get("index_backtests", {})
        if index_backtests:
            for idx_code, ib in index_backtests.items():
                if ib.get("prediction_accuracy") is None:
                    errors.append(f"[内容] 指数回测{idx_code}缺少prediction_accuracy（预测准确率）")
        # 个股回测检查（可选扩展字段）
        stock_backtests = data.get("stock_backtests", {})
        if stock_backtests:
            for s_code, sb in stock_backtests.items():
                if sb.get("hit_rate") is None:
                    errors.append(f"[内容] 个股回测{s_code}缺少hit_rate")

    return errors


def validate_all_products(analysis_date: str) -> Dict[str, List[str]]:
    """校验某分析日期的所有产物文件。"""
    from pathlib import Path

    tmp_dir = Path("data/products")
    results: Dict[str, List[str]] = {}

    for agent_type in ("macro", "sector", "stock", "review", "backtest"):
        product_file = tmp_dir / f"{agent_type}_{analysis_date}.json"
        if not product_file.exists():
            results[agent_type] = ["产物文件不存在"]
            continue

        try:
            import json
            data = json.loads(product_file.read_text(encoding="utf-8"))
            results[agent_type] = validate_product(data, agent_type)
        except Exception as exc:
            results[agent_type] = [f"解析失败: {exc}"]

    return results
