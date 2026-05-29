"""
StageRunner —— Stage 执行运行器。
负责构建执行上下文、调用 Agent、处理并行任务。
"""
import asyncio
import json
from typing import Dict, Any, Optional


class StageRunner:
    """Stage 执行运行器"""

    def __init__(self, agents: Dict[str, Any]):
        self.agents = agents
        self.semaphore = asyncio.Semaphore(3)  # 控制并发数

    async def run_s1(self, context: dict) -> dict:
        """S1: 宏观分析"""
        agent = self.agents.get("S1")
        if not agent:
            return self._mock_result("S1", context)

        date = context.get("date", "")
        prompt = f"请基于以下日期进行宏观分析：{date}"
        if "audit_feedback" in context:
            prompt += f"\n\n【审核反馈——上一轮被拒绝的原因，请针对性修正】\n{context['audit_feedback']}"

        result = await agent.run(prompt)
        return self._parse_agent_result(result)

    async def run_s2(self, context: dict) -> dict:
        """S2: 板块分析"""
        agent = self.agents.get("S2")
        if not agent:
            return self._mock_result("S2", context)

        state = context.get("state")
        s1_product = state.products.get("S1", {}) if state else {}
        prompt = f"请基于 S1 宏观分析结论，进行板块选择。\nS1 结论：{json.dumps(s1_product, ensure_ascii=False, default=str)}"
        if "audit_feedback" in context:
            prompt += f"\n\n【审核反馈】\n{context['audit_feedback']}"

        result = await agent.run(prompt)
        return self._parse_agent_result(result)

    async def run_s3(self, context: dict) -> dict:
        """S3: 个股筛选（含并行子任务）"""
        agent = self.agents.get("S3")
        if not agent:
            return self._mock_result("S3", context)

        state = context.get("state")
        candidates = []
        if state and "S2" in state.products:
            candidates = state.products["S2"].get("candidates", [])

        if not candidates:
            candidates = [{"code": "000001", "name": "平安银行"}, {"code": "000002", "name": "万科A"}]

        batch_context = f"候选池：{json.dumps(candidates, ensure_ascii=False, default=str)}"
        if "audit_feedback" in context:
            batch_context += f"\n\n【审核反馈】\n{context['audit_feedback']}"

        async def analyze_one(stock: dict) -> dict:
            async with self.semaphore:
                stock_prompt = f"{batch_context}\n\n当前分析股票：{stock['code']} {stock['name']}"
                result = await agent.run(stock_prompt)
                return {
                    "code": stock["code"],
                    "name": stock["name"],
                    "analysis": result.final_output if hasattr(result, "final_output") else str(result),
                }

        tasks = [analyze_one(stock) for stock in candidates]
        results = await asyncio.gather(*tasks)

        return {
            "stocks": results,
            "count": len(results),
            "date": context.get("date", "")
        }

    async def run_s4(self, context: dict) -> dict:
        """S4: 计算验算"""
        agent = self.agents.get("S4")
        if not agent:
            return {"calc_passed": True, "target_prices": {}, "formulas": {}}

        result = await agent.run("请进行估值计算验算")
        return self._parse_agent_result(result)

    async def run_s6(self, context: dict) -> dict:
        """S6: Fresh Context 反向审计"""
        agent = self.agents.get("S6")
        if not agent:
            return {"audit_result": "mock audit", "issues_found": []}

        state = context.get("state")
        audit_kit = self._compact_for_audit(state.products if state else {})
        prompt = f"请审计以下分析结论：\n{json.dumps(audit_kit, ensure_ascii=False, default=str)}"
        result = await agent.run(prompt)
        return {
            "audit_result": result.final_output if hasattr(result, "final_output") else str(result),
            "audit_kit": audit_kit,
            "issues_found": []
        }

    async def run_s7(self, context: dict) -> dict:
        """S7: 回测验证"""
        agent = self.agents.get("S7")
        if not agent:
            return {"backtest_passed": True, "backtest_result": {}}

        prompt = "请进行回测验证"
        if "audit_feedback" in context:
            prompt += f"\n\n【审核反馈】\n{context['audit_feedback']}"

        result = await agent.run(prompt)
        return self._parse_agent_result(result)

    async def run_s8(self, context: dict) -> dict:
        """S8: 报告整合"""
        agent = self.agents.get("S8")
        if not agent:
            return {"report": "mock report"}

        result = await agent.run("请整合生成最终报告")
        return self._parse_agent_result(result)

    def _parse_agent_result(self, result: Any) -> dict:
        """解析 Agent 输出为字典"""
        if hasattr(result, "final_output"):
            output = result.final_output
        else:
            output = str(result)

        # 尝试解析 JSON
        try:
            if isinstance(output, str):
                return json.loads(output)
        except Exception:
            pass

        return {"output": output}

    def _mock_result(self, stage: str, context: dict) -> dict:
        """Mock 结果（Agent 未配置时使用）"""
        mocks = {
            "S1": {
                "direction": "neutral",
                "position_coeff": 0.5,
                "macro_score": 65,
                "core_conclusion": "宏观经济处于震荡整理阶段"
            },
            "S2": {
                "top_sectors": ["消费", "医药"],
                "sector_scores": {"消费": 75, "医药": 70},
                "candidates": [
                    {"code": "000001", "name": "平安银行"},
                    {"code": "000002", "name": "万科A"},
                    {"code": "600519", "name": "贵州茅台"}
                ]
            },
            "S3": {
                "stocks": [
                    {"code": "600519", "name": "贵州茅台", "pe": 28.5},
                    {"code": "000001", "name": "平安银行", "pe": 6.2}
                ],
                "count": 2
            }
        }
        return mocks.get(stage, {"output": "mock"})

    @staticmethod
    def _compact_for_audit(products: dict) -> dict:
        """从产物中提取审计 kit（压缩后的关键事实）"""
        return {
            "macro_position": products.get("S1", {}).get("position_coeff", "N/A"),
            "top_sector": f"{products.get('S2', {}).get('top_sectors', ['N/A'])[0]}"
                          if products.get('S2', {}).get('top_sectors') else "N/A",
            "selected_stocks": [
                f"{s.get('code')}: {s.get('name')}"
                for s in products.get("S3", {}).get("stocks", [])
            ],
            "calc_target_price": products.get("S4", {}).get("target_prices", {}),
        }
