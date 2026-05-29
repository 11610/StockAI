"""
DeterministicGrader —— Layer 1 确定性评分器。
零 LLM，纯代码判断。能写代码判断的，绝不用 LLM Judge。
"""
from collections import Counter
from typing import Dict, List, Any

from pydantic import ValidationError
from stockai_v5_kimi.validation.rules import PRODUCT_SCHEMAS, REQUIRED_FIELDS


class DeterministicGrader:
    """Layer 1：确定性评分器。零 LLM，纯代码判断。"""

    def grade_format(self, product: dict, stage: str) -> float:
        """格式合规评分"""
        schema = PRODUCT_SCHEMAS.get(stage)
        if not schema:
            return 100.0
        try:
            schema.model_validate(product)
            return 100.0
        except ValidationError as e:
            errors = e.errors()
            return max(0, 100 - len(errors) * 10)

    def grade_data_completeness(self, product: dict, stage: str) -> float:
        """数据完整评分"""
        required = REQUIRED_FIELDS.get(stage, [])
        if not required:
            return 100.0
        missing = [f for f in required if f not in product or product[f] is None]
        return (1 - len(missing) / len(required)) * 100

    def grade_trajectory(self, execution_log: list) -> dict:
        """
        轨迹评估：检查执行路径质量。
        关键发现：bad paths reaching correct answers 虚增 20-40% 通过率。
        """
        issues = []

        expected_order = ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]
        actual_stages = [log["stage"] for log in execution_log if log.get("action") == "advance"]

        # 检查 Stage 顺序
        filtered = [s for s in actual_stages if s in expected_order]
        if filtered != expected_order[:len(filtered)]:
            issues.append(f"Stage 顺序异常: {filtered}")

        # 检查重复执行
        stage_counts = Counter([log["stage"] for log in execution_log if log.get("action") == "execute_start"])
        for stage, count in stage_counts.items():
            if count > 3:
                issues.append(f"{stage} 执行 {count} 次，存在稳定性问题")

        # 检查工具调用效率
        tool_calls = sum(1 for log in execution_log if "tool_call" in log)
        if tool_calls > 50:
            issues.append(f"工具调用过多 ({tool_calls})，存在效率问题")

        return {
            "score": max(0, 100 - len(issues) * 15),
            "issues": issues,
            "path_quality": "clean" if not issues else "degraded"
        }

    def grade(self, state) -> dict:
        """综合评分"""
        scores = {}

        for stage, product in state.products.items():
            scores[f"{stage}_format"] = self.grade_format(product, stage)
            scores[f"{stage}_completeness"] = self.grade_data_completeness(product, stage)

        traj = self.grade_trajectory(state.execution_log)
        scores["trajectory"] = traj["score"]

        return {
            "scores": scores,
            "total": sum(scores.values()) / len(scores) if scores else 0,
            "issues": traj.get("issues", [])
        }
