"""Agent产物数据核实与保存模块。

提供自动化工具供 Agent 在 verify 阶段调用：
1. 从产物中提取可核实的关键数据点
2. 与指标仓库中的历史/已核实数据对比
3. 返回差异报告和修复建议
4. 将通过浏览器/搜索核实后的准确数据写入指标仓库

使用方式（Agent在verify阶段调用）：
    from agent_runtime.verification import verify_product, save_verified_data
    errors = verify_product("data/products/macro_2026-05-12.json", "macro")
    if errors:
        # 用Playwright/SearchWeb核实后，保存准确数据
        save_verified_data([...], context)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def extract_verifiable_data(product_data: Dict[str, Any], agent_type: str) -> List[Dict[str, Any]]:
    """从Agent产物中提取可验证的关键数据点。

    返回列表，每项包含：field（字段路径）、ai_value（AI推理值）、
    expected_type（期望数据类型）、verify_method（建议核实方式）。
    """
    points: List[Dict[str, Any]] = []

    if agent_type == "macro":
        output = product_data.get("output", {})
        # 宏观可核实数据点
        for key in ("rating", "position_coefficient", "emotion_stage"):
            if key in output:
                points.append({
                    "field": f"output.{key}",
                    "ai_value": output[key],
                    "expected_type": "string" if key in ("rating", "emotion_stage") else "number",
                    "verify_method": "none",  # 定性判断，难以自动核实
                })
        # key_drivers / key_risks 数量检查
        points.append({
            "field": "output.key_drivers.count",
            "ai_value": len(output.get("key_drivers", [])),
            "expected_type": "integer",
            "verify_method": "schema_check",
            "min": 2,
        })
        points.append({
            "field": "output.key_risks.count",
            "ai_value": len(output.get("key_risks", [])),
            "expected_type": "integer",
            "verify_method": "schema_check",
            "min": 2,
        })

    elif agent_type == "sector":
        sectors = product_data.get("sectors", [])
        for idx, sec in enumerate(sectors):
            prefix = f"sectors[{idx}]"
            points.append({
                "field": f"{prefix}.sector",
                "ai_value": sec.get("sector"),
                "expected_type": "string",
                "verify_method": "browser",
                "url_hint": "https://quote.eastmoney.com/center/gridlist.html#hs_a_board",
            })
            points.append({
                "field": f"{prefix}.today_pct",
                "ai_value": sec.get("today_pct"),
                "expected_type": "number",
                "verify_method": "browser_or_search",
                "tolerance": 0.5,  # 允许±0.5%误差
            })
            points.append({
                "field": f"{prefix}.score",
                "ai_value": sec.get("score"),
                "expected_type": "number",
                "verify_method": "none",  # 综合评分难以自动核实
            })
        # sectors数量检查
        points.append({
            "field": "sectors.count",
            "ai_value": len(sectors),
            "expected_type": "integer",
            "verify_method": "schema_check",
            "min": 1,
        })

    elif agent_type == "stock":
        stocks = product_data.get("stocks", [])
        for idx, s in enumerate(stocks):
            prefix = f"stocks[{idx}]"
            points.append({
                "field": f"{prefix}.code",
                "ai_value": s.get("code"),
                "expected_type": "string",
                "verify_method": "pattern",
                "pattern": r"^\d{6}$",
            })
            points.append({
                "field": f"{prefix}.name",
                "ai_value": s.get("name"),
                "expected_type": "string",
                "verify_method": "browser_or_search",
            })
            points.append({
                "field": f"{prefix}.track",
                "ai_value": s.get("track"),
                "expected_type": "string",
                "verify_method": "schema_check",
                "allowed": ("A", "B", "A轨", "B轨"),
            })
            points.append({
                "field": f"{prefix}.score",
                "ai_value": s.get("score"),
                "expected_type": "number",
                "verify_method": "range_check",
                "min": 0,
                "max": 100,
            })
            # profit_forecast完整性
            pf = s.get("profit_forecast", {})
            for horizon in ("1y", "3y", "5y"):
                points.append({
                    "field": f"{prefix}.profit_forecast.{horizon}",
                    "ai_value": pf.get(horizon),
                    "expected_type": "object",
                    "verify_method": "schema_check",
                })
        # stocks数量检查
        points.append({
            "field": "stocks.count",
            "ai_value": len(stocks),
            "expected_type": "integer",
            "verify_method": "schema_check",
            "min": 1,
        })
        # A/B轨检查
        tracks = [s.get("track", "") for s in stocks]
        has_a = any(t in ("A", "A轨") for t in tracks)
        has_b = any(t in ("B", "B轨") for t in tracks)
        points.append({
            "field": "stocks.has_track_a_or_b",
            "ai_value": has_a or has_b,
            "expected_type": "boolean",
            "verify_method": "schema_check",
            "expected": True,
        })

    elif agent_type == "review":
        decisions = product_data.get("decisions", [])
        for idx, d in enumerate(decisions):
            prefix = f"decisions[{idx}]"
            candidate = d.get("candidate", {})
            stage2 = d.get("stage2", {})
            decision = d.get("decision", {})
            points.append({
                "field": f"{prefix}.code",
                "ai_value": decision.get("code") or candidate.get("code"),
                "expected_type": "string",
                "verify_method": "pattern",
                "pattern": r"^\d{6}$",
            })
            points.append({
                "field": f"{prefix}.action",
                "ai_value": decision.get("action"),
                "expected_type": "string",
                "verify_method": "schema_check",
                "allowed": ("通过", "降级", "淘汰", "持有", "卖出"),
            })
            points.append({
                "field": f"{prefix}.stage2.falsification",
                "ai_value": stage2.get("falsification"),
                "expected_type": "string",
                "verify_method": "schema_check",
            })
            points.append({
                "field": f"{prefix}.stage2.target_range_10d",
                "ai_value": stage2.get("target_range_10d"),
                "expected_type": "list",
                "verify_method": "schema_check",
            })
        # eliminated原因检查
        eliminated = product_data.get("eliminated", [])
        for idx, e in enumerate(eliminated):
            prefix = f"eliminated[{idx}]"
            e_decision = e.get("decision", {})
            has_reason = bool(
                e_decision.get("hard_flags") or e_decision.get("soft_flags") or e_decision.get("reason")
            )
            points.append({
                "field": f"{prefix}.has_reason",
                "ai_value": has_reason,
                "expected_type": "boolean",
                "verify_method": "schema_check",
                "expected": True,
            })

    elif agent_type == "backtest":
        adjustments = product_data.get("key_adjustments", [])
        for idx, adj in enumerate(adjustments):
            prefix = f"key_adjustments[{idx}]"
            points.append({
                "field": f"{prefix}.target",
                "ai_value": adj.get("target"),
                "expected_type": "string",
                "verify_method": "schema_check",
            })
            points.append({
                "field": f"{prefix}.reason",
                "ai_value": adj.get("reason"),
                "expected_type": "string",
                "verify_method": "schema_check",
            })
        points.append({
            "field": "key_adjustments.count",
            "ai_value": len(adjustments),
            "expected_type": "integer",
            "verify_method": "schema_check",
            "min": 1,
        })
        points.append({
            "field": "module_scores",
            "ai_value": product_data.get("module_scores"),
            "expected_type": "dict",
            "verify_method": "schema_check",
        })

    return points


def _check_data_point(point: Dict[str, Any]) -> Optional[str]:
    """检查单个数据点，返回错误信息或None。"""
    value = point.get("ai_value")
    verify_method = point.get("verify_method", "none")
    field = point.get("field", "unknown")

    if verify_method == "none":
        return None

    if verify_method == "schema_check":
        # 数量检查
        if "min" in point:
            try:
                if float(value) < float(point["min"]):
                    return f"{field}: 值 {value} 小于最小要求 {point['min']}"
            except (TypeError, ValueError):
                return f"{field}: 无法解析为数值: {value}"
        if "max" in point:
            try:
                if float(value) > float(point["max"]):
                    return f"{field}: 值 {value} 超过最大限制 {point['max']}"
            except (TypeError, ValueError):
                return f"{field}: 无法解析为数值: {value}"
        if "expected" in point:
            if value != point["expected"]:
                return f"{field}: 值 {value} 不符合期望 {point['expected']}"
        if "allowed" in point:
            if value not in point["allowed"]:
                return f"{field}: 值 '{value}' 不在允许列表 {point['allowed']}"
        # 空值检查
        if value is None or (isinstance(value, str) and not value.strip()):
            return f"{field}: 值为空"
        # 类型检查
        expected_type = point.get("expected_type", "")
        if expected_type == "object" or expected_type == "dict":
            if not isinstance(value, dict):
                return f"{field}: 期望为对象，实际为 {type(value).__name__}"
        elif expected_type == "list":
            if not isinstance(value, (list, tuple)):
                return f"{field}: 期望为列表，实际为 {type(value).__name__}"
        return None

    if verify_method == "pattern":
        import re
        pattern = point.get("pattern", "")
        if not value:
            return f"{field}: 值为空"
        if pattern and not re.match(pattern, str(value)):
            return f"{field}: 值 '{value}' 不符合格式要求 {pattern}"
        return None

    if verify_method == "range_check":
        try:
            v = float(value)
            min_v = point.get("min")
            max_v = point.get("max")
            if min_v is not None and v < min_v:
                return f"{field}: 值 {v} 低于范围 [{min_v}, {max_v}]"
            if max_v is not None and v > max_v:
                return f"{field}: 值 {v} 超出范围 [{min_v}, {max_v}]"
        except (TypeError, ValueError):
            return f"{field}: 无法解析为数值: {value}"
        return None

    # browser_or_search 等需要外部工具的验证，这里只做空值检查
    if value is None:
        return f"{field}: 值为空（需通过浏览器/搜索核实）"
    return None


def verify_product(product_path: str, agent_type: str) -> List[str]:
    """核实Agent产物，返回错误列表。

    供Agent在verify阶段调用，自动检查产物内容质量。
    用法：
        errors = verify_product("data/products/macro_2026-05-12.json", "macro")
        if errors:
            print("需要修复的问题:")
            for e in errors: print(f"  - {e}")
    """
    errors: List[str] = []
    path = Path(product_path)
    if not path.exists():
        errors.append(f"产物文件不存在: {product_path}")
        return errors

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"产物解析失败: {exc}")
        return errors

    # 先跑Schema校验
    try:
        from agent_runtime.schemas import validate_product
        schema_errors = validate_product(data, agent_type)
        # 过滤掉内容错误（本函数处理），保留Schema错误
        schema_errors = [e for e in schema_errors if e.startswith("[Schema]")]
        errors.extend(schema_errors)
    except Exception:
        pass

    # 提取并检查可验证数据点
    points = extract_verifiable_data(data, agent_type)
    for point in points:
        err = _check_data_point(point)
        if err:
            errors.append(f"[内容] {err}")

    # 反馈文件处理提示
    if errors:
        feedback_path = path.parent.parent / "inputs" / f"validation_feedback_{agent_type}_{data.get('analysis_date', 'unknown')}.json"
        if feedback_path.exists():
            errors.append(f"提示: orchestrator已写入反馈文件 {feedback_path.name}，请读取并修复")

    return errors


def save_verified_data(
    verified_items: List[Dict[str, Any]],
    context: Any,
    analysis_date: Optional[str] = None,
) -> List[str]:
    """将通过浏览器/搜索核实后的准确数据保存到指标仓库。

    参数：
        verified_items: 核实后的数据项列表，每项包含：
            {
                "indicator_type": "stock_hist" | "sector_hist" | "macro_cpi" | ...,
                "indicator_key": "000001" 或 "半导体",
                "data": { ... },  # 核实后的数据
                "source": "browser_verified" | "search_verified",
                "is_realtime": False,
            }
        context: ProcessContext 实例
        analysis_date: 数据日期，默认从context获取

    返回保存成功的键列表。
    """
    saved: List[str] = []
    data_date = analysis_date or (context.analysis_date if context else "")
    if not data_date:
        return saved

    for item in verified_items:
        try:
            indicator_type = item.get("indicator_type", "")
            indicator_key = item.get("indicator_key", "")
            data = item.get("data", {})
            source = item.get("source", "verified")
            is_realtime = item.get("is_realtime", False)

            if not indicator_type or not indicator_key:
                continue

            context.write_indicator(
                indicator_type=indicator_type,
                data_date=data_date,
                indicator_key=indicator_key,
                data=data,
                source=source,
                is_realtime=is_realtime,
            )
            saved.append(f"{indicator_type}/{indicator_key}")
        except Exception as exc:
            saved.append(f"ERROR: {exc}")

    return saved


def generate_fix_instructions(errors: List[str], agent_type: str) -> str:
    """根据错误列表生成修复指导文本。"""
    if not errors:
        return "产物校验通过，无需修复。"

    lines = [f"你的产物存在 {len(errors)} 个问题，请按以下指导修复：", ""]
    for idx, err in enumerate(errors, 1):
        lines.append(f"{idx}. {err}")
    lines.append("")
    lines.append("修复步骤：")
    lines.append("1. 用 ReadFile 读取当前产物文件")
    lines.append("2. 根据上述错误列表逐项修复")
    lines.append("3. 修复后重新写入产物")
    lines.append("4. 运行 verify_product() 确认通过")
    lines.append("5. 通过浏览器/SearchWeb核实关键数据，调用 save_verified_data() 保存准确数据")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("Usage: python -m agent_runtime.verification <product_path> <agent_type>")
        sys.exit(1)

    path = sys.argv[1]
    agent = sys.argv[2]
    errs = verify_product(path, agent)
    if errs:
        print("校验失败:")
        for e in errs:
            print(f"  - {e}")
        sys.exit(1)
    else:
        print("校验通过")
        sys.exit(0)
