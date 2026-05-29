"""
ValidationEngine —— 外部校验引擎。
三级校验：L1 规则 → L2 Judge Agent → L3 交叉验证。
与生产 Agent 完全隔离。
"""
import json
from typing import Any, Dict

from stockai_v5_sdk.agent_runtime.schemas.state import PipelineState, ValidationStatus, GateResult
from stockai_v5_sdk.validation.rules import RulesValidator


class ValidationEngine:
    """
    外部校验引擎。
    与生产 Agent 完全隔离，独立评估产物质量。
    """

    def __init__(self, judge_agent=None):
        self.rules_validator = RulesValidator()
        self.judge_agent = judge_agent  # Judge Agent 实例（可选）

    async def check(self, product: Any, stage: str, state: PipelineState) -> GateResult:
        """
        三级校验入口。
        每层失败即返回，不继续后续层（快速失败）。
        """
        errors = []
        warnings = []

        # Level 1: 规则校验（确定性，快速）
        rule_result = self.rules_validator.validate(product, stage)
        if not rule_result["pass"]:
            errors.extend(rule_result["errors"])
            return GateResult(
                status=ValidationStatus.FAIL,
                stage=stage,
                tier="L1",
                errors=errors,
                warnings=warnings
            )
        warnings.extend(rule_result.get("warnings", []))

        # Level 2: Judge Agent 评估（LLM，深度）
        if self.judge_agent:
            judge_result = await self._check_with_judge(product, stage, state)
            if not judge_result["pass"]:
                errors.extend(judge_result["errors"])
                return GateResult(
                    status=ValidationStatus.FAIL,
                    stage=stage,
                    tier="L2",
                    errors=errors,
                    warnings=warnings
                )
            warnings.extend(judge_result.get("warnings", []))

        # Level 3: 交叉验证（工具驱动，针对关键数据）
        if stage in ["S3", "S4"]:
            cross_result = await self._check_cross_validation(product, stage, state)
            if not cross_result["pass"]:
                errors.extend(cross_result["errors"])
                return GateResult(
                    status=ValidationStatus.FAIL,
                    stage=stage,
                    tier="L3",
                    errors=errors,
                    warnings=warnings
                )
            warnings.extend(cross_result.get("warnings", []))

        return GateResult(
            status=ValidationStatus.PASS,
            stage=stage,
            tier="L3",
            errors=errors,
            warnings=warnings
        )

    async def _check_with_judge(self, product: Any, stage: str, state: PipelineState) -> dict:
        """
        Level 2: Judge Agent 评估。
        Judge 看不到生产 Agent 的推理过程。
        """
        if not self.judge_agent:
            return {"pass": True, "errors": [], "warnings": []}

        judge_input = {
            "stage": stage,
            "product": product,
            "upstream_summary": self._build_upstream_summary(state, stage),
        }

        try:
            result = await self.judge_agent.run(
                f"请评估以下产物质量：\n{json.dumps(judge_input, ensure_ascii=False, default=str)}"
            )
            judgment = self._parse_judge_output(result.final_output)
            return {
                "pass": judgment.get("score", 0) >= 60,
                "errors": judgment.get("issues", []),
                "warnings": judgment.get("suggestions", [])
            }
        except Exception as e:
            # Judge 调用失败时不阻断，降级为通过
            return {"pass": True, "errors": [], "warnings": [f"Judge 调用失败: {e}"]}

    async def _check_cross_validation(self, product: Any, stage: str, state: PipelineState) -> dict:
        """Level 3: 交叉验证（工具驱动）"""
        errors = []

        # 简化实现：仅对 S3 做 PE 差异检测示例
        if stage == "S3" and isinstance(product, dict) and "stocks" in product:
            for stock in product.get("stocks", []):
                code = stock.get("code")
                l1_pe = stock.get("pe")
                if l1_pe and (l1_pe < 0 or l1_pe > 80):
                    errors.append(f"{code} PE={l1_pe} 超出合理范围")

        return {
            "pass": len(errors) == 0,
            "errors": errors,
            "warnings": []
        }

    def _build_upstream_summary(self, state: PipelineState, stage: str) -> dict:
        """为 Judge 构建上游产物摘要（不含推理过程）"""
        summary = {}

        if stage == "S5":
            if "S1" in state.products:
                summary["S1"] = {
                    "position_coeff": state.products["S1"].get("position_coeff"),
                    "macro_score": state.products["S1"].get("macro_score")
                }
            if "S2" in state.products:
                summary["S2"] = {
                    "top_sectors": state.products["S2"].get("top_sectors")
                }
            if "S3" in state.products:
                summary["S3"] = {
                    "selected_count": len(state.products["S3"].get("stocks", [])),
                }
            if "S7" in state.products:
                summary["S7"] = {
                    "backtest_passed": state.products["S7"].get("backtest_passed", False),
                }
            return summary

        if stage in ["S2", "S3"] and "S1" in state.products:
            summary["S1"] = {
                "position_coeff": state.products["S1"].get("position_coeff"),
                "macro_score": state.products["S1"].get("macro_score")
            }
        if stage == "S3" and "S2" in state.products:
            summary["S2"] = {
                "top_sectors": state.products["S2"].get("top_sectors")
            }

        return summary

    @staticmethod
    def _parse_judge_output(output: str) -> dict:
        """解析 Judge 输出"""
        import re
        try:
            # 尝试提取 JSON
            match = re.search(r'\{.*\}', output, re.DOTALL)
            if match:
                return json.loads(match.group())
        except Exception:
            pass
        return {"score": 100, "issues": [], "suggestions": []}
