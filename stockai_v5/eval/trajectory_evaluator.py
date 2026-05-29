"""轨迹评估器 —— Trajectory Evaluation

2026 核心洞察：评估执行路径，而非仅看最终输出。
"""
from __future__ import annotations
from typing import Dict, Any, List
from collections import Counter


class TrajectoryEvaluator:
    """
    轨迹评估器：评估 Agent 的执行路径质量。
    核心假设：正确的答案通过错误的路径获得，是不可接受的。
    """

    def __init__(self):
        # S5 为 TOTAL_AUDIT 阶段，无 execute_start，故不在此列
        self.expected_order = ["S1", "S2", "S3", "S4", "S6", "S7", "S8"]

    def evaluate(self, execution_log: List[Dict[str, Any]]) -> Dict[str, Any]:
        """评估执行日志，返回问题列表"""
        issues = []

        # 1. 检查 Stage 顺序
        actual_stages = [log["stage"] for log in execution_log if log["action"] == "execute_start"]
        if actual_stages != self.expected_order:
            issues.append(f"Stage 顺序异常: {actual_stages}")

        # 2. 检查重复执行（不必要的重试）
        stage_counts = Counter(actual_stages)
        for stage, count in stage_counts.items():
            if count > 2:
                issues.append(f"{stage} 执行 {count} 次，存在稳定性问题")

        # 3. 检查校验触发率
        validate_counts = sum(1 for log in execution_log if log["action"] == "validate_start")
        execute_counts = sum(1 for log in execution_log if log["action"] == "execute_start")
        if execute_counts > 0 and validate_counts < execute_counts:
            issues.append("校验触发率不足，存在跳过关卡风险")

        # 4. 检查人工介入频率
        interventions = [log for log in execution_log if log["action"] == "max_retry_exceeded"]
        if len(interventions) > 1:
            issues.append(f"多次触发人工介入({len(interventions)})，系统稳定性差")

        # 5. 检查审核反馈是否被消费
        # 每次 audit_fail 对应一次 retry，最后一次 audit_fail 可能触发 max_retry_exceeded 而无 retry
        audit_fails = [log for log in execution_log if log["action"] == "audit_fail"]
        retries_after_audit = [log for log in execution_log
                               if log["action"] == "retry" and log.get("failure_type") == "audit"]
        if not (len(retries_after_audit) <= len(audit_fails) <= len(retries_after_audit) + 1):
            issues.append("审核失败与重试次数不匹配")

        return {
            "passed": len(issues) == 0,
            "issues": issues,
            "metrics": {
                "stage_count": len(actual_stages),
                "retry_count": sum(1 for log in execution_log if log["action"] == "retry"),
                "intervention_count": len(interventions),
                "audit_count": sum(1 for log in execution_log if log["action"] == "audit_start"),
            }
        }
