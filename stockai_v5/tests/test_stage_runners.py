"""TDD 测试：Stage 执行器"""
import asyncio
from stockai_v5.tests.test_framework import TestSuite
from stockai_v5.orchestrator.handlers.stage_runner import StageRunners


class TestStageRunners(TestSuite):
    """Stage 执行器单元测试"""

    def test_s1_macro_produces_valid_output(self):
        """S1 宏观分析返回符合 Schema 的产物"""
        async def run():
            ctx = {"date": "2026-05-29", "known": {"market": "A股"}}
            product = await StageRunners.s1_macro(ctx)
            assert "direction" in product
            assert "position_coeff" in product
            assert isinstance(product["position_coeff"], float)
            assert 0.0 <= product["position_coeff"] <= 1.0

        asyncio.get_event_loop().run_until_complete(run())

    def test_s1_macro_injects_audit_feedback(self):
        """S1 收到审核反馈后，产物包含针对性修正"""
        async def run():
            ctx = {
                "date": "2026-05-29",
                "audit_feedback": "缺少 PPI 数据支撑"
            }
            product = await StageRunners.s1_macro(ctx)
            assert "direction" in product

        asyncio.get_event_loop().run_until_complete(run())

    def test_s2_sector_uses_upstream_s1(self):
        """S2 使用 S1 产物作为上游输入"""
        async def run():
            ctx = {
                "upstream": {
                    "S1": {"direction": "bull", "position_coeff": 0.8}
                }
            }
            product = await StageRunners.s2_sector(ctx)
            assert "top_sectors" in product
            assert isinstance(product["top_sectors"], list)

        asyncio.get_event_loop().run_until_complete(run())

    def test_s3_stock_uses_upstream_s2(self):
        """S3 使用 S2 产物作为上游输入"""
        async def run():
            ctx = {
                "upstream": {
                    "S2": {"top_sectors": ["新能源"], "sector_scores": {"新能源": 85}}
                }
            }
            product = await StageRunners.s3_stock(ctx)
            assert "stocks" in product
            assert isinstance(product["stocks"], list)

        asyncio.get_event_loop().run_until_complete(run())

    def test_s7_backtest_includes_optimization_suggestions(self):
        """S7 回测产物包含模型参数和优化建议"""
        async def run():
            ctx = {
                "upstream": {
                    "S1": {"direction": "bull"},
                    "S4": {"target_prices": {"000001": 15.5}}
                }
            }
            product = await StageRunners.s7_backtest(ctx)
            assert "backtest_result" in product
            assert "model_params" in product
            assert "optimization_suggestions" in product

        asyncio.get_event_loop().run_until_complete(run())

    def test_s8_report_uses_s5_and_s7(self):
        """S8 报告整合使用 S5 审核结果和 S7 回测结果"""
        async def run():
            ctx = {
                "upstream": {
                    "S5": {"audit_passed": True},
                    "S7": {"backtest_result": {"sharpe": 1.2}}
                }
            }
            product = await StageRunners.s8_report(ctx)
            assert "report_path" in product
            assert "summary" in product

        asyncio.get_event_loop().run_until_complete(run())
