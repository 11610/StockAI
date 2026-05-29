"""TDD 测试：StageAuditor + TotalAuditor"""
import asyncio
from stockai_v5.tests.test_framework import TestSuite
from stockai_v5.validation.auditor import StageAuditor, TotalAuditor
from stockai_v5.orchestrator.state import ValidationStatus


class TestStageAuditor(TestSuite):
    """StageAuditor 单元测试"""

    def test_s1_pass_with_complete_data(self):
        """S1 数据完整 → PASS"""
        async def run():
            auditor = StageAuditor("S1")
            product = {"direction": "bull", "position_coeff": 0.8, "macro_score": 75}
            result = await auditor.audit(product, "S1", {})
            assert result.status == ValidationStatus.PASS

        asyncio.get_event_loop().run_until_complete(run())

    def test_s1_fail_missing_fields(self):
        """S1 缺少必填字段 → FAIL"""
        async def run():
            auditor = StageAuditor("S1")
            product = {"direction": "bull"}  # 缺少 position_coeff, macro_score
            result = await auditor.audit(product, "S1", {})
            assert result.status == ValidationStatus.FAIL
            assert "position_coeff" in result.feedback

        asyncio.get_event_loop().run_until_complete(run())

    def test_s2_pass_consistent_with_s1(self):
        """S2 与 S1 一致 → PASS"""
        async def run():
            auditor = StageAuditor("S2")
            product = {"top_sectors": ["银行"], "sector_scores": {"银行": 80}}
            upstream = {"S1": {"direction": "bear"}}
            result = await auditor.audit(product, "S2", upstream)
            assert result.status == ValidationStatus.PASS

        asyncio.get_event_loop().run_until_complete(run())

    def test_s2_fail_high_beta_in_bear_market(self):
        """S1 建议减仓但 S2 选了高β板块 → FAIL"""
        async def run():
            auditor = StageAuditor("S2")
            product = {"top_sectors": ["新能源"], "sector_scores": {"新能源": 85}}
            upstream = {"S1": {"direction": "bear"}}
            result = await auditor.audit(product, "S2", upstream)
            assert result.status == ValidationStatus.FAIL
            assert "高β" in result.feedback

        asyncio.get_event_loop().run_until_complete(run())

    def test_s3_fail_stock_not_in_recommended_sector(self):
        """S3 个股不在 S2 推荐板块中 → FAIL"""
        async def run():
            auditor = StageAuditor("S3")
            product = {"stocks": [{"code": "000001", "name": "平安", "sector": "金融"}]}
            upstream = {"S2": {"top_sectors": ["新能源"]}}
            result = await auditor.audit(product, "S3", upstream)
            assert result.status == ValidationStatus.FAIL
            assert "不在推荐板块" in result.feedback

        asyncio.get_event_loop().run_until_complete(run())

    def test_s7_fail_extremely_negative_sharpe(self):
        """S7 夏普比率过低(<-2) → FAIL"""
        async def run():
            auditor = StageAuditor("S7")
            product = {
                "backtest_result": {"sharpe": -2.5},
                "model_params": {"threshold": 0.5}
            }
            result = await auditor.audit(product, "S7", {})
            assert result.status == ValidationStatus.FAIL
            assert "夏普比率" in result.feedback

        asyncio.get_event_loop().run_until_complete(run())


class TestTotalAuditor(TestSuite):
    """TotalAuditor 单元测试"""

    def test_all_consistent_pass(self):
        """四阶段产物一致 → PASS"""
        async def run():
            auditor = TotalAuditor()
            products = {
                "S1": {"direction": "bull", "position_coeff": 0.8},
                "S2": {"top_sectors": ["新能源"], "sector_scores": {"新能源": 85}},
                "S3": {"stocks": [{"code": "000001", "sector": "新能源"}]},
                "S7": {
                    "backtest_result": {"sharpe": 1.2, "max_drawdown": 0.15},
                    "model_params": {"threshold": 0.5},
                    "optimization_suggestions": {"prompt": "加强数据校验"}
                }
            }
            result = await auditor.audit(products)
            assert result.status == ValidationStatus.PASS

        asyncio.get_event_loop().run_until_complete(run())

    def test_bear_with_high_beta_sectors(self):
        """S1 建议减仓但 S2 选了高β板块 → FAIL，定位 S2"""
        async def run():
            auditor = TotalAuditor()
            products = {
                "S1": {"direction": "bear"},
                "S2": {"top_sectors": ["新能源"]},
                "S3": {"stocks": []},
                "S7": {"backtest_result": {}, "model_params": {}}
            }
            result = await auditor.audit(products)
            assert result.status == ValidationStatus.FAIL
            assert result.problem_stage == "S2"
            assert "高β" in result.feedback

        asyncio.get_event_loop().run_until_complete(run())

    def test_stock_not_in_sector(self):
        """S3 个股不在 S2 推荐板块中 → FAIL，定位 S3"""
        async def run():
            auditor = TotalAuditor()
            products = {
                "S1": {"direction": "bull"},
                "S2": {"top_sectors": ["新能源"]},
                "S3": {"stocks": [{"code": "000001", "sector": "金融"}]},
                "S7": {"backtest_result": {}, "model_params": {}}
            }
            result = await auditor.audit(products)
            assert result.status == ValidationStatus.FAIL
            assert result.problem_stage == "S3"

        asyncio.get_event_loop().run_until_complete(run())

    def test_s7_threshold_too_aggressive_in_bear(self):
        """S1 建议减仓但 S7 参数过于激进 → FAIL，定位 S7"""
        async def run():
            auditor = TotalAuditor()
            products = {
                "S1": {"direction": "bear"},
                "S2": {"top_sectors": ["银行"]},
                "S3": {"stocks": [{"code": "000001", "sector": "银行"}]},
                "S7": {
                    "backtest_result": {"sharpe": 0.8},
                    "model_params": {"threshold": 0.1},
                    "optimization_suggestions": {}
                }
            }
            result = await auditor.audit(products)
            assert result.status == ValidationStatus.FAIL
            assert result.problem_stage == "S7"
            assert "过于激进" in result.feedback

        asyncio.get_event_loop().run_until_complete(run())

    def test_s7_max_drawdown_too_high(self):
        """S7 最大回撤超过50% → FAIL，定位 S7"""
        async def run():
            auditor = TotalAuditor()
            products = {
                "S1": {"direction": "bull"},
                "S2": {"top_sectors": ["新能源"]},
                "S3": {"stocks": [{"code": "000001", "sector": "新能源"}]},
                "S7": {
                    "backtest_result": {"sharpe": 1.5, "max_drawdown": 0.6},
                    "model_params": {"threshold": 0.5}
                }
            }
            result = await auditor.audit(products)
            assert result.status == ValidationStatus.FAIL
            assert result.problem_stage == "S7"
            assert "最大回撤" in result.feedback

        asyncio.get_event_loop().run_until_complete(run())
