"""测试 AnthropicAdapter 与 StockAI 集成"""
import asyncio
import os
from dotenv import load_dotenv

load_dotenv("stockai_v5/.env")

from stockai_v5.agent_runtime.anthropic_adapter import AnthropicAdapter
from stockai_v5.agent_runtime.agent_adapter import RetryableAgentAdapter


async def test_adapter():
    print("=== 测试 AnthropicAdapter ===")
    adapter = AnthropicAdapter()

    print("\n1. macro persona 测试...")
    result = await adapter.run("请基于日期 2026-05-29 进行宏观分析", persona="macro")
    print(f"  结果: {result}")
    assert "direction" in result
    assert "position_coeff" in result
    print("  macro 通过")

    print("\n2. sector persona 测试...")
    result = await adapter.run("S1 宏观方向为 bear，请推荐板块", persona="sector")
    print(f"  结果: {result}")
    assert "top_sectors" in result
    print("  sector 通过")

    print("\n3. stock persona 测试...")
    result = await adapter.run('推荐板块为 ["银行", "电力"]，请筛选个股', persona="stock")
    print(f"  结果: {result}")
    assert "stocks" in result
    print("  stock 通过")

    print("\n=== 所有测试通过！===")


async def test_retryable():
    print("\n=== 测试 RetryableAgentAdapter 包装 ===")
    inner = AnthropicAdapter()
    adapter = RetryableAgentAdapter(inner, max_retries=2)

    result = await adapter.run("请基于日期 2026-05-29 进行宏观分析", persona="macro")
    print(f"  结果: {result}")
    assert "direction" in result
    print("  Retryable 包装通过")


async def main():
    await test_adapter()
    await test_retryable()
    print("\nAnthropicAdapter 可以投入生产使用。")


if __name__ == "__main__":
    asyncio.run(main())
