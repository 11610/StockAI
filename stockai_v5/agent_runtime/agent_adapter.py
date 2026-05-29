"""Agent 抽象接口层 —— 隔离 Stage Runner 与具体 Agent SDK 实现

v5.1 设计：
- AgentAdapter 是抽象基类，定义 `run(prompt: str, persona: str)` 接口
- MockAgentAdapter 提供当前的 mock 实现
- OpenAIAgentAdapter（预留）未来集成 OpenAI Agent SDK

StageRunner 通过 AgentAdapter 调用 Agent，不感知底层是 Mock 还是真实 SDK。
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Dict, Any
import json


class AgentAdapter(ABC):
    """Agent 调用抽象接口

    每个 Stage 的 runner 通过此接口与 LLM Agent 交互，
    上层代码不依赖具体的 SDK 实现。
    """

    @abstractmethod
    async def run(self, prompt: str, persona: str = "") -> Dict[str, Any]:
        """执行 Agent 调用，返回结构化 JSON 产物

        Args:
            prompt: 发送给 Agent 的提示词
            persona: Agent 角色标识（macro/sector/stock/calc 等）

        Returns:
            解析后的 JSON dict
        """
        ...


class MockAgentAdapter(AgentAdapter):
    """Mock Agent 适配器 —— 用于 TDD 和离线测试"""

    async def run(self, prompt: str, persona: str = "") -> Dict[str, Any]:
        response = await _mock_llm_agent(prompt, persona)
        return json.loads(response)


async def _mock_llm_agent(prompt: str, persona: str = "") -> str:
    """Mock LLM Agent：根据 persona 返回结构化模拟响应"""
    if persona == "macro":
        return '{"direction": "bull", "position_coeff": 0.8, "macro_score": 75, "reasoning": "PPI回升，PMI扩张"}'

    if persona == "sector":
        return '{"top_sectors": ["新能源", "AI"], "sector_scores": {"新能源": 85, "AI": 78}, "reasoning": "政策利好"}'

    if persona == "stock":
        return '{"stocks": [{"code": "000001", "name": "平安银行", "sector": "新能源", "score": 82}]}'

    if persona == "calc":
        return '{"target_prices": {"000001": 15.5}, "pe_ratios": {"000001": 8.2}}'

    if persona == "fresh":
        return '{"fresh_context_check": "passed", "consistency_score": 95}'

    if persona == "backtest":
        return '{"backtest_result": {"sharpe": 1.2, "max_drawdown": 0.15}, "model_params": {"threshold": 0.5}, "optimization_suggestions": {"prompt": "加强宏观数据校验"}}'

    if persona == "report":
        return '{"report_path": "reports/2026-05-29/daily.md", "summary": "建议持仓80%，关注新能源板块"}'

    return '{"status": "ok", "data": {}}'


# 全局默认 adapter 实例（可通过依赖注入覆盖）
_default_adapter: AgentAdapter | None = None


def get_default_adapter() -> AgentAdapter:
    """获取全局默认 Agent 适配器"""
    global _default_adapter
    if _default_adapter is None:
        _default_adapter = MockAgentAdapter()
    return _default_adapter


class RetryableAgentAdapter(AgentAdapter):
    """带重试退避的 Agent 适配器包装器

    对底层 AgentAdapter 的调用失败时，自动按指数退避策略重试。
    """

    def __init__(
        self,
        inner: AgentAdapter,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        exceptions: tuple = (Exception,),
    ):
        self.inner = inner
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exceptions = exceptions

    async def run(self, prompt: str, persona: str = "") -> Dict[str, Any]:
        import asyncio
        import random

        last_error = None
        for attempt in range(self.max_retries + 1):
            try:
                return await self.inner.run(prompt, persona)
            except self.exceptions as e:
                last_error = e
                if attempt < self.max_retries:
                    delay = min(self.base_delay * (2 ** attempt), self.max_delay)
                    jitter = delay * 0.1 * (2 * random.random() - 1)
                    await asyncio.sleep(delay + jitter)
        raise last_error


def set_default_adapter(adapter: AgentAdapter) -> None:
    """设置全局默认 Agent 适配器（用于测试或切换 SDK）"""
    global _default_adapter
    _default_adapter = adapter
