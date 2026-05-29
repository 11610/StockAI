"""Stage 执行器 —— S1-S8 各 Stage 的具体执行逻辑

v5.1 设计：每个 Stage 是一个独立的 async 函数，接收上下文，返回产物 dict。
通过 AgentAdapter 调用底层 Agent，不直接依赖具体 SDK 实现。
"""
from __future__ import annotations
from typing import Dict, Any, Callable

from stockai_v5.agent_runtime.agent_adapter import get_default_adapter


# ==== Stage Runner 工厂 ====

class StageRunners:
    """S1-S8 Stage 执行器集合"""

    @staticmethod
    async def s1_macro(ctx: Dict[str, Any]) -> Dict[str, Any]:
        """S1：宏观分析"""
        date = ctx.get("date", "")
        known = ctx.get("known", {})
        feedback = ctx.get("audit_feedback", "")

        prompt = f"请基于日期 {date} 进行宏观分析。"
        if known:
            prompt += f" 已知条件: {known}。"
        if feedback:
            prompt += f" 【审核反馈】{feedback}"

        adapter = get_default_adapter()
        return await adapter.run(prompt, "macro")

    @staticmethod
    async def s2_sector(ctx: Dict[str, Any]) -> Dict[str, Any]:
        """S2：板块分析"""
        upstream = ctx.get("upstream", {})
        s1 = upstream.get("S1", {})
        feedback = ctx.get("audit_feedback", "")

        prompt = f"请基于宏观分析 {s1} 进行板块选择。"
        if feedback:
            prompt += f" 【审核反馈】{feedback}"

        adapter = get_default_adapter()
        return await adapter.run(prompt, "sector")

    @staticmethod
    async def s3_stock(ctx: Dict[str, Any]) -> Dict[str, Any]:
        """S3：个股筛选"""
        upstream = ctx.get("upstream", {})
        s2 = upstream.get("S2", {})
        feedback = ctx.get("audit_feedback", "")

        prompt = f"请基于板块分析 {s2} 进行个股筛选。"
        if feedback:
            prompt += f" 【审核反馈】{feedback}"

        adapter = get_default_adapter()
        return await adapter.run(prompt, "stock")

    @staticmethod
    async def s4_calc(ctx: Dict[str, Any]) -> Dict[str, Any]:
        """S4：计算验算"""
        upstream = ctx.get("upstream", {})
        s1 = upstream.get("S1", {})
        s3 = upstream.get("S3", {})

        prompt = f"请基于宏观 {s1} 和个股 {s3} 进行计算验算。"
        adapter = get_default_adapter()
        return await adapter.run(prompt, "calc")

    @staticmethod
    async def s6_fresh(ctx: Dict[str, Any]) -> Dict[str, Any]:
        """S6：Fresh Context 反向审计"""
        prompt = "请执行 Fresh Context 反向审计。"
        adapter = get_default_adapter()
        return await adapter.run(prompt, "fresh")

    @staticmethod
    async def s7_backtest(ctx: Dict[str, Any]) -> Dict[str, Any]:
        """S7：回测验证"""
        upstream = ctx.get("upstream", {})
        s1 = upstream.get("S1", {})
        s4 = upstream.get("S4", {})
        feedback = ctx.get("audit_feedback", "")

        prompt = f"请基于宏观 {s1} 和计算 {s4} 进行回测验证。"
        if feedback:
            prompt += f" 【审核反馈】{feedback}"

        adapter = get_default_adapter()
        return await adapter.run(prompt, "backtest")

    @staticmethod
    async def s8_report(ctx: Dict[str, Any]) -> Dict[str, Any]:
        """S8：报告整合"""
        upstream = ctx.get("upstream", {})
        s5 = upstream.get("S5", {})
        s7 = upstream.get("S7", {})
        date = ctx.get("date", "")

        prompt = f"请基于审核结果 {s5} 和回测 {s7} 生成报告。"
        adapter = get_default_adapter()
        result = await adapter.run(prompt, "report")
        # 动态替换日期到 report_path
        if date and "report_path" in result:
            result["report_path"] = f"reports/{date}/daily.md"
        return result

    @classmethod
    def get_all(cls) -> Dict[str, Callable]:
        """返回所有 Stage runner"""
        return {
            "S1": cls.s1_macro,
            "S2": cls.s2_sector,
            "S3": cls.s3_stock,
            "S4": cls.s4_calc,
            "S6": cls.s6_fresh,
            "S7": cls.s7_backtest,
            "S8": cls.s8_report,
        }
