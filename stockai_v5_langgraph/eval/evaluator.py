"""
Eval 评测器
基于架构方案 v5.1 设计
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List

from orchestrator.state import PipelineState


class EvalReport:
    """评测报告"""
    def __init__(self, pipeline_id: str):
        self.pipeline_id = pipeline_id
        self.total_score = 0.0
        self.dimensions: Dict[str, float] = {}
        self.issues: List[str] = []
        self.trajectory_quality = "unknown"
        self.generated_at = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return {
            "pipeline_id": self.pipeline_id,
            "total_score": self.total_score,
            "dimensions": self.dimensions,
            "issues": self.issues,
            "trajectory_quality": self.trajectory_quality,
            "generated_at": self.generated_at,
        }


class Evaluator:
    """
    Eval 评测器：三层评估金字塔
    """

    def __init__(self):
        self.eval_dir = Path("data/eval")
        self.eval_dir.mkdir(parents=True, exist_ok=True)

    async def evaluate(self, state: PipelineState) -> EvalReport:
        """评测流水线产物"""
        report = EvalReport(state["pipeline_id"])

        # Layer 1: 确定性评分
        format_score = self._grade_format(state)
        data_score = self._grade_data_completeness(state)
        verify_score = self._grade_verify_coverage(state)
        trajectory_score = self._grade_trajectory(state)

        # Layer 2: 轨迹评估
        path_score = self._check_path_quality(state)
        efficiency_score = self._check_efficiency(state)

        # 计算总分（加权）
        report.dimensions = {
            "format_compliance": format_score,
            "data_completeness": data_score,
            "verify_coverage": verify_score,
            "trajectory_compliance": trajectory_score,
            "path_quality": path_score,
            "efficiency": efficiency_score,
        }

        report.total_score = (
            format_score * 0.20 +
            data_score * 0.15 +
            verify_score * 0.10 +
            trajectory_score * 0.15 +
            path_score * 0.20 +
            efficiency_score * 0.20
        )

        # 轨迹质量判定
        if trajectory_score >= 90 and path_score >= 90:
            report.trajectory_quality = "excellent"
        elif trajectory_score >= 70 and path_score >= 70:
            report.trajectory_quality = "good"
        elif trajectory_score >= 50:
            report.trajectory_quality = "acceptable"
        else:
            report.trajectory_quality = "degraded"

        # 收集 issues
        report.issues = self._collect_issues(state)

        # 保存报告
        self._save_report(report)

        return report

    def _grade_format(self, state: PipelineState) -> float:
        """格式合规评分"""
        scores = []
        for stage, product in state.get("products", {}).items():
            if not isinstance(product, dict):
                scores.append(0)
                continue
            # 检查必填字段
            required = self._get_required_fields(stage)
            missing = [f for f in required if f not in product or product[f] is None]
            score = max(0, 100 - len(missing) * 20)
            scores.append(score)

        return sum(scores) / len(scores) if scores else 0

    def _grade_data_completeness(self, state: PipelineState) -> float:
        """数据完整评分"""
        products = state.get("products", {})
        if not products:
            return 0

        total_fields = 0
        present_fields = 0
        for product in products.values():
            if isinstance(product, dict):
                for key, val in product.items():
                    total_fields += 1
                    if val is not None:
                        present_fields += 1

        return (present_fields / total_fields * 100) if total_fields > 0 else 0

    def _grade_verify_coverage(self, state: PipelineState) -> float:
        """验证覆盖评分"""
        verify_records = state.get("verify_records", [])
        if not verify_records:
            return 50  # 无记录时给中等分

        l3_count = sum(1 for r in verify_records if r.get("verify_level") == "L3")
        l2_count = sum(1 for r in verify_records if r.get("verify_level") == "L2")
        total = len(verify_records)

        # L3 越多分越高
        score = min(100, (l3_count * 40 + l2_count * 30) / total + 30) if total > 0 else 50
        return score

    def _grade_trajectory(self, state: PipelineState) -> float:
        """轨迹合规评分"""
        log = state.get("execution_log", [])
        issues = []

        # 检查 Stage 顺序
        expected_stages = ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]
        # S5 通过 total_audit_complete 执行，其他通过 execute_start
        actual_stages = []
        for entry in log:
            action = entry.get("action", "")
            stage = entry.get("stage")
            if action == "execute_start" or (action == "total_audit_complete" and stage == "S5"):
                actual_stages.append(stage)

        # 去重并保持顺序
        seen = set()
        ordered_stages = []
        for s in actual_stages:
            if s and s not in seen and s in expected_stages:
                seen.add(s)
                ordered_stages.append(s)

        if ordered_stages != expected_stages[:len(ordered_stages)]:
            issues.append(f"Stage 顺序异常: {ordered_stages}")

        # 检查校验触发率
        validate_count = 0
        for entry in log:
            action = entry.get("action", "")
            if "validate" in action or action == "total_audit_complete":
                validate_count += 1
        execute_count = len(ordered_stages)
        if execute_count > 0 and validate_count < execute_count:
            issues.append(f"校验触发率不足: {validate_count}/{execute_count}")

        # 检查重试次数
        retry_count = sum(1 for entry in log if entry.get("action") == "retry")
        if retry_count > 5:
            issues.append(f"重试次数过多: {retry_count}")

        return max(0, 100 - len(issues) * 20)

    def _check_path_quality(self, state: PipelineState) -> float:
        """路径质量评分"""
        log = state.get("execution_log", [])

        # 检查工具调用次数
        tool_calls = sum(1 for entry in log if "tool" in str(entry))
        if tool_calls > 50:
            return 60
        elif tool_calls > 30:
            return 75

        # 检查人工介入
        interventions = len(state.get("pending_interventions", []))
        if interventions > 0:
            return max(0, 100 - interventions * 30)

        return 100

    def _check_efficiency(self, state: PipelineState) -> float:
        """效率评分"""
        log = state.get("execution_log", [])

        # 检查重试分布
        retry_entries = [e for e in log if e.get("action") == "retry"]
        retry_stages = {}
        for e in retry_entries:
            stage = e.get("stage", "unknown")
            retry_stages[stage] = retry_stages.get(stage, 0) + 1

        # 70% Stage 0 次重试为优秀
        total_stages = len([e for e in log if e.get("action") == "execute_start"])
        stages_with_retry = len(retry_stages)

        if total_stages > 0:
            clean_ratio = 1 - (stages_with_retry / total_stages)
            return clean_ratio * 100

        return 100

    def _collect_issues(self, state: PipelineState) -> List[str]:
        """收集所有 issues"""
        issues = []

        # 校验失败记录
        for gate in state.get("gate_results", []):
            if gate.get("status") == "fail":
                issues.append(f"{gate.get('stage')} {gate.get('tier')} 校验失败: {gate.get('errors', [])}")

        # 产物缺失
        expected_products = ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"]
        products = state.get("products", {})
        for stage in expected_products:
            if stage not in products:
                issues.append(f"缺少 {stage} 产物")

        return issues

    def _get_required_fields(self, stage: str) -> List[str]:
        """获取 Stage 必填字段"""
        fields = {
            "S1": ["direction", "position_coeff", "macro_score", "core_conclusion"],
            "S2": ["top_sectors", "candidates"],
            "S3": ["stocks", "count"],
            "S4": ["calc_results", "calc_passed"],
            "S5": ["audit_passed", "cross_stage_consistent"],
            "S6": ["audit_result", "issues_found"],
            "S7": ["backtest_passed", "backtest_result"],
            "S8": ["report_path", "report_summary"],
        }
        return fields.get(stage, [])

    def _save_report(self, report: EvalReport):
        """保存评测报告"""
        report_path = self.eval_dir / f"{report.pipeline_id}_report.json"
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
