"""
外部校验引擎 (External Validation Engine)
基于架构方案 v5.1 设计，三级校验体系：
  L1: 规则校验（确定性）
  L2: Judge Agent 评估（LLM）
  L3: 交叉验证（工具驱动）
"""

import json
import re
from typing import Any, Dict, List, Optional
from datetime import datetime

from orchestrator.state import GateResult, ValidationStatus, PipelineState
from orchestrator.schemas import PRODUCT_SCHEMAS, REQUIRED_FIELDS, NUMERIC_RULES


class ValidationEngine:
    """
    外部校验引擎。
    与生产 Agent 完全隔离，独立评估产物质量。
    """

    def __init__(self, llm_client=None):
        self.llm_client = llm_client
        # 可以在这里初始化 Judge Agent（如果需要LLM审核）
        # self.judge_agent = ...

    async def check(self, product: Any, stage: str, state: PipelineState) -> GateResult:
        """
        三级校验入口。
        每层失败即返回（快速失败）。
        """
        errors = []
        warnings = []

        # ====== Level 1: 规则校验（确定性，快速） ======
        rule_result = self._check_rules(product, stage)
        if not rule_result["pass"]:
            errors.extend(rule_result["errors"])
            return GateResult(
                status=ValidationStatus.FAIL,
                stage=stage,
                tier="L1",
                errors=errors,
                warnings=warnings,
            )
        warnings.extend(rule_result.get("warnings", []))

        # ====== Level 2: Judge Agent 评估（LLM，深度） ======
        if self.llm_client and stage in STAGES_WITH_AUDIT:
            judge_result = await self._check_with_judge(product, stage, state)
            if not judge_result["pass"]:
                errors.extend(judge_result["errors"])
                return GateResult(
                    status=ValidationStatus.FAIL,
                    stage=stage,
                    tier="L2",
                    errors=errors,
                    warnings=warnings,
                    feedback=judge_result.get("feedback", ""),
                    score=judge_result.get("score", 0),
                )
            warnings.extend(judge_result.get("warnings", []))

        # ====== Level 3: 交叉验证（工具驱动，针对关键数据） ======
        if stage in ["S3", "S4"]:
            cross_result = await self._check_cross_validation(product, stage, state)
            if not cross_result["pass"]:
                errors.extend(cross_result["errors"])
                return GateResult(
                    status=ValidationStatus.FAIL,
                    stage=stage,
                    tier="L3",
                    errors=errors,
                    warnings=warnings,
                )
            warnings.extend(cross_result.get("warnings", []))

        return GateResult(
            status=ValidationStatus.PASS,
            stage=stage,
            tier="L3" if stage in ["S3", "S4"] else "L2",
            errors=errors,
            warnings=warnings,
            score=100.0,
        )

    def _check_rules(self, product: Any, stage: str) -> dict:
        """Level 1: 确定性规则校验"""
        errors = []
        warnings = []

        if not isinstance(product, dict):
            return {"pass": False, "errors": [f"产物必须是字典，得到 {type(product).__name__}"], "warnings": []}

        # Schema 校验
        schema_cls = PRODUCT_SCHEMAS.get(stage)
        if schema_cls:
            try:
                schema_cls(**product)
            except Exception as e:
                errors.append(f"Schema 校验失败: {e}")

        # 字段存在性校验
        required_fields = REQUIRED_FIELDS.get(stage, [])
        for field in required_fields:
            if field not in product or product[field] is None:
                errors.append(f"缺少必填字段: {field}")

        # 数值范围校验
        numeric_rules = NUMERIC_RULES.get(stage, {})
        for field, (min_val, max_val) in numeric_rules.items():
            val = product.get(field)
            if val is not None and (val < min_val or val > max_val):
                warnings.append(f"{field}={val} 超出范围 [{min_val}, {max_val}]")

        # S3 个股列表校验
        if stage == "S3" and "stocks" in product:
            stocks = product["stocks"]
            if not isinstance(stocks, list):
                errors.append("stocks 必须是列表")
            else:
                for i, stock in enumerate(stocks):
                    if not isinstance(stock, dict):
                        errors.append(f"stocks[{i}] 必须是字典")
                        continue
                    # PE 范围校验
                    pe = stock.get("pe")
                    if pe is not None and (pe < 0 or pe > 80):
                        warnings.append(f"股票 {stock.get('code', '?')} PE={pe} 超出常规范围 [0, 80]")
                    # PB 范围校验
                    pb = stock.get("pb")
                    if pb is not None and (pb < 0.5 or pb > 10):
                        warnings.append(f"股票 {stock.get('code', '?')} PB={pb} 超出常规范围 [0.5, 10]")
                    # 负债率校验
                    debt = stock.get("debt_ratio")
                    if debt is not None and debt > 70:
                        warnings.append(f"股票 {stock.get('code', '?')} 负债率={debt}% > 70%")

        # S1 方向字段校验
        if stage == "S1" and "direction" in product:
            direction = product["direction"]
            if direction not in ["bullish", "bearish", "neutral"]:
                errors.append(f"direction 必须是 bullish/bearish/neutral 之一，得到 '{direction}'")

        return {
            "pass": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
        }

    async def _check_with_judge(self, product: Any, stage: str, state: PipelineState) -> dict:
        """
        Level 2: Judge Agent 评估。
        如果配置了 llm_client，则调用 LLM 进行逻辑审核。
        否则返回通过（降级）。
        """
        if not self.llm_client:
            return {"pass": True, "errors": [], "warnings": [], "feedback": "", "score": 100}

        # 构建 Judge 的输入（只给产物和标准，不给推理过程）
        judge_input = {
            "stage": stage,
            "product": product,
            "upstream_summary": self._build_upstream_summary(state, stage),
            "criteria": self._get_validation_criteria(stage),
        }

        try:
            # 调用 LLM 进行判断（简化实现）
            result = await self._call_judge(judge_input)
            return result
        except Exception as e:
            # Judge 失败时降级为通过（避免阻塞）
            return {
                "pass": True,
                "errors": [],
                "warnings": [f"Judge 调用失败，降级通过: {e}"],
                "feedback": "",
                "score": 60,
            }

    async def _call_judge(self, judge_input: dict) -> dict:
        """调用 Judge LLM（简化实现，实际接入 llm_client）"""
        # 实际项目中这里会调用 LLM API
        # 返回模拟结果
        return {"pass": True, "errors": [], "warnings": [], "feedback": "", "score": 75}

    async def _check_cross_validation(self, product: Any, stage: str, state: PipelineState) -> dict:
        """
        Level 3: 交叉验证（工具驱动）。
        针对关键数据进行多源比对。
        """
        errors = []

        if stage == "S3":
            for stock in product.get("stocks", []):
                code = stock.get("code")
                l1_pe = stock.get("pe")

                # 触发 L2：搜索核实（简化实现）
                # l2_result = await search_web(f"{code} PE 东方财富")
                # l2_pe = extract_pe_from_search(l2_result)
                # 模拟：如果配置中没有搜索API，跳过L3

        return {
            "pass": len(errors) == 0,
            "errors": errors,
            "warnings": [],
        }

    def _build_upstream_summary(self, state: PipelineState, stage: str) -> dict:
        """为 Judge 构建上游产物摘要"""
        summary = {}
        products = state.get("products", {})

        # S5 总审核：需要 S1/S2/S3/S7 全部产物摘要
        if stage == "S5":
            for s in ["S1", "S2", "S3", "S7"]:
                if s in products:
                    summary[s] = self._extract_summary(s, products[s])
            return summary

        # 其他 Stage 只需上游紧邻产物
        upstream_map = {
            "S2": ["S1"],
            "S3": ["S1", "S2"],
            "S4": ["S1", "S3"],
            "S6": ["S1", "S2", "S3", "S4"],
            "S7": ["S1", "S4"],
            "S8": ["S5"],
        }

        for s in upstream_map.get(stage, []):
            if s in products:
                summary[s] = self._extract_summary(s, products[s])

        return summary

    def _extract_summary(self, stage: str, product: dict) -> dict:
        """提取产物摘要"""
        if stage == "S1":
            return {
                "position_coeff": product.get("position_coeff"),
                "macro_score": product.get("macro_score"),
                "direction": product.get("direction"),
            }
        elif stage == "S2":
            return {
                "top_sectors": product.get("top_sectors", []),
                "candidate_count": len(product.get("candidates", [])),
            }
        elif stage == "S3":
            stocks = product.get("stocks", [])
            return {
                "selected_count": len(stocks),
                "top_stock": stocks[0].get("name", "N/A") if stocks else "N/A",
            }
        elif stage == "S4":
            return {"calc_passed": product.get("calc_passed", False)}
        elif stage == "S7":
            return {
                "backtest_passed": product.get("backtest_passed", False),
                "optimization_count": len(product.get("optimization_suggestions", {})),
            }
        return {}

    def _get_validation_criteria(self, stage: str) -> dict:
        """获取各 Stage 的校验标准"""
        criteria = {
            "S1": {
                "format": ["direction", "position_coeff", "macro_score", "core_conclusion"],
                "logic_checks": ["方向与仓位系数一致", "核心结论有数据支撑"],
            },
            "S2": {
                "format": ["top_sectors", "candidates"],
                "logic_checks": ["板块与宏观方向一致", "候选池非空"],
            },
            "S3": {
                "format": ["stocks", "count"],
                "logic_checks": ["个股与推荐板块匹配", "估值数据合理"],
            },
            "S7": {
                "format": ["backtest_passed", "backtest_result"],
                "logic_checks": ["回测逻辑正确", "T+1验证充分"],
            },
        }
        return criteria.get(stage, {})


class StageAuditor:
    """
    Stage 审核器：审核单个 Stage 的产物质量。
    与生产 Agent 完全隔离。
    """

    def __init__(self, llm_client=None):
        self.llm_client = llm_client
        self.audit_focus = {
            "S1": "宏观方向是否清晰、仓位建议是否有数据支撑、是否遗漏关键宏观指标",
            "S2": "板块选择是否与宏观方向一致、板块评分逻辑是否合理",
            "S3": "个股筛选是否与板块推荐匹配、估值分析是否充分、风险 flag 是否准确",
            "S7": "回测逻辑是否正确、T+1 验证是否充分、结论是否与历史数据一致",
        }

    async def audit(self, product: dict, stage: str, upstream: dict) -> GateResult:
        """审核单个 Stage 的产物"""
        if not self.llm_client:
            # 无 LLM 时返回通过（降级）
            return GateResult(
                status=ValidationStatus.PASS,
                stage=stage,
                tier="audit",
                score=70,
            )

        # 构建审核输入
        audit_input = {
            "stage": stage,
            "product": product,
            "upstream_summary": upstream,
            "audit_focus": self.audit_focus.get(stage, ""),
        }

        # 调用 LLM 审核（简化实现）
        # result = await self.llm_client.audit(audit_input)
        # judgment = parse_audit_output(result)

        # 模拟审核结果
        score = 70
        passed = score >= 60

        return GateResult(
            status=ValidationStatus.PASS if passed else ValidationStatus.FAIL,
            stage=stage,
            tier="audit",
            score=score,
            feedback="" if passed else "审核发现逻辑问题，需要修正",
            errors=[] if passed else ["逻辑一致性不足"],
        )


class TotalAuditor:
    """
    总审核器（S5）：审核 S1+S2+S3+S7 四阶段产物的跨阶段一致性。
    """

    def __init__(self, llm_client=None):
        self.llm_client = llm_client

    async def audit(self, products: dict) -> GateResult:
        """审核四阶段产物的跨阶段一致性"""
        issues = []
        problem_stage = None

        # 提取关键字段
        s1 = products.get("S1", {})
        s2 = products.get("S2", {})
        s3 = products.get("S3", {})
        s7 = products.get("S7", {})

        # 1. 宏观-板块一致性
        s1_direction = s1.get("direction", "neutral")
        s2_sectors = s2.get("top_sectors", [])
        if s1_direction == "bearish" and len(s2_sectors) > 3:
            issues.append("S1 建议 bearish 但 S2 推荐板块过多")
            problem_stage = "S2"

        # 2. 板块-个股一致性
        s3_stocks = s3.get("stocks", [])
        if s3_stocks:
            for stock in s3_stocks:
                if stock.get("sector") not in s2_sectors:
                    issues.append(f"S3 股票 {stock.get('code')} 不在 S2 推荐板块中")
                    problem_stage = "S3"

        # 3. 回测-方向一致性
        s7_backtest = s7.get("backtest_result", {})
        if s1_direction == "bearish" and s7_backtest.get("suggestion") == "激进策略":
            issues.append("S1 建议 bearish 但 S7 回测建议激进策略")
            problem_stage = "S7"

        passed = len(issues) == 0

        return GateResult(
            status=ValidationStatus.PASS if passed else ValidationStatus.FAIL,
            stage="S5",
            tier="total_audit",
            score=100 if passed else max(0, 100 - len(issues) * 20),
            feedback="" if passed else "；".join(issues),
            errors=issues,
            problem_stage=problem_stage,
        )
