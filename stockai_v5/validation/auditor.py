"""StageAuditor + TotalAuditor —— v5.1 审核层实现

每个分析 Stage（S1/S2/S3/S7）有独立的 StageAuditor。
S5 TotalAuditor 在 S7 之后执行，审核 S1+S2+S3+S7 四阶段一致性。
"""
from __future__ import annotations
from typing import Dict, Any, Optional
import json

from stockai_v5.orchestrator.state import ValidationStatus
from stockai_v5.validation.engine import AuditResult


class StageAuditor:
    """
    单 Stage 审核器。
    评价单阶段产物质量（4 维度：数据充分性、逻辑自洽性、推理完整性、与上游一致性）。
    """

    def __init__(self, stage: str, model: str = "mock"):
        self.stage = stage
        self.model = model

    async def audit(self, product: Dict[str, Any], stage: str, upstream: Dict[str, Any]) -> AuditResult:
        """审核单阶段产物"""
        # Mock 实现：实际应调用独立 Judge Agent
        # 基于启发式规则模拟审核结果
        errors = []

        # 通用检查：产物不能为空
        if not product:
            return AuditResult(
                status=ValidationStatus.FAIL,
                feedback="产物为空",
                issues=["产物为空"]
            )

        from stockai_v5.config import get_config
        cfg = get_config().auditor

        # S1 审核维度
        if stage == "S1":
            for field in cfg.s1_required_fields:
                if field not in product:
                    errors.append(f"缺少 {field} 字段")

        # S2 审核维度
        elif stage == "S2":
            if "top_sectors" not in product or not product.get("top_sectors"):
                errors.append("未推荐板块")
            # 检查与上游 S1 的一致性
            s1 = upstream.get("S1", {})
            if s1.get("direction") == "bear" and product.get("top_sectors"):
                # 熊市选了高β板块（简化检查）
                high_beta = cfg.high_beta_sectors
                sectors = product.get("top_sectors", [])
                if any(s in high_beta for s in sectors):
                    errors.append("宏观建议减仓但选了高β板块")

        # S3 审核维度
        elif stage == "S3":
            stocks = product.get("stocks", [])
            if len(stocks) == 0:
                errors.append("未筛选出个股")
            # 检查与上游 S2 的一致性
            s2 = upstream.get("S2", {})
            top_sectors = s2.get("top_sectors", [])
            for stock in stocks:
                if stock.get("sector") not in top_sectors:
                    errors.append(f"个股 {stock.get('code')} 不在推荐板块中")

        # S7 审核维度
        elif stage == "S7":
            if "backtest_result" not in product:
                errors.append("缺少回测结果")
            if "model_params" not in product:
                errors.append("缺少模型参数")
            # 检查回测结果合理性（夏普比率仅作警告，不直接判定失败）
            bt = product.get("backtest_result", {})
            sharpe = bt.get("sharpe", 0)
            if sharpe < -2:
                errors.append("夏普比率过低(<-2)，策略风险极高")
            max_drawdown = bt.get("max_drawdown", 0)
            if max_drawdown > 0.8:
                errors.append("最大回撤超过80%，风险不可控")

        if errors:
            return AuditResult(
                status=ValidationStatus.FAIL,
                feedback="; ".join(errors),
                issues=errors
            )

        return AuditResult(status=ValidationStatus.PASS)


class TotalAuditor:
    """
    总审核器（S5）。
    在 S7 之后执行，审核 S1+S2+S3+S7 四阶段产物的跨阶段一致性。
    """

    def __init__(self, model: str = "mock"):
        self.model = model

    async def audit(self, products: Dict[str, Dict[str, Any]]) -> AuditResult:
        """审核四阶段跨阶段一致性"""
        s1 = products.get("S1", {})
        s2 = products.get("S2", {})
        s3 = products.get("S3", {})
        s7 = products.get("S7", {})

        from stockai_v5.config import get_config
        cfg = get_config().auditor

        issues = []

        # 1. 宏观-板块一致性
        direction = s1.get("direction", "neutral")
        top_sectors = s2.get("top_sectors", [])
        high_beta_sectors = cfg.high_beta_sectors

        if direction == "bear" and any(s in high_beta_sectors for s in top_sectors):
            issues.append("S1建议减仓但S2选了高β板块")

        if direction == "bull" and not top_sectors:
            issues.append("S1建议加仓但S2未推荐板块")

        # 2. 板块-个股一致性
        s3_stocks = s3.get("stocks", [])
        for stock in s3_stocks:
            if stock.get("sector") not in top_sectors:
                issues.append(f"S3个股{stock.get('code')}不在S2推荐板块{top_sectors}中")

        # 3. 宏观-个股一致性
        if direction == "bear" and len(s3_stocks) > 5:
            issues.append("S1判断熊市但S3选了过多个股")

        # 4. 回测-方向一致性（v5.1 新增）
        s7_opt = s7.get("optimization_suggestions", {})
        s7_params = s7.get("model_params", {})

        # 检查 S7 模型参数是否与 S1 方向矛盾
        threshold = s7_params.get("threshold", 0.5)
        if direction == "bear" and threshold < cfg.bear_aggressive_threshold:
            issues.append("S1建议减仓但S7回测参数阈值过低（过于激进）")

        # 检查 S7 优化建议是否与前期分析一致
        if s7_opt.get("prompt") and "忽略宏观" in str(s7_opt.get("prompt")):
            issues.append("S7优化建议试图忽略宏观分析，与S1矛盾")

        # 5. 参数合理性
        bt_result = s7.get("backtest_result", {})
        max_drawdown = bt_result.get("max_drawdown", 0)
        if max_drawdown > cfg.max_drawdown_threshold:
            issues.append(f"S7回测最大回撤超过{cfg.max_drawdown_threshold*100:.0f}%，参数过于激进")

        if issues:
            # 定位问题 Stage：根据第一个 issue 的内容推断
            problem_stage = self._locate_stage(issues[0])
            return AuditResult(
                status=ValidationStatus.FAIL,
                feedback="; ".join(issues),
                problem_stage=problem_stage,
                issues=issues
            )

        return AuditResult(status=ValidationStatus.PASS)

    def _locate_stage(self, issue: str) -> Optional[str]:
        """根据 issue 描述定位问题 Stage"""
        if "S1" in issue and "S2" in issue:
            return "S2"  # 板块违背宏观，问题在 S2
        if "S2" in issue and "S3" in issue:
            return "S3"  # 个股违背板块，问题在 S3
        if "S1" in issue and "S3" in issue:
            return "S3"  # 个股违背宏观，问题在 S3
        if "S7" in issue:
            return "S7"  # 回测相关问题
        if "S1" in issue:
            return "S1"
        if "S2" in issue:
            return "S2"
        if "S3" in issue:
            return "S3"
        return None
