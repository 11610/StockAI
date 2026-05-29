import asyncio
import json
import os
from dotenv import load_dotenv

load_dotenv("stockai_v5/.env")

from agents.tool import ToolContext
from stockai_v5.agent_runtime.tools import (
    query_knowledge_base, web_search, deep_think,
    reset_telemetry, get_telemetry, save_telemetry, print_telemetry_report,
    _search_in_knowledge_base
)

class MockContext:
    pass

def make_ctx(tool_name="test"):
    return ToolContext(
        context=MockContext(),
        tool_name=tool_name,
        tool_call_id="test-call-001",
        tool_arguments="{}",
    )

async def test_knowledge_base():
    print("\n=== 测试知识库查询 ===")
    ctx = make_ctx()

    # 测试查询宏观经济指标
    result = await query_knowledge_base.on_invoke_tool(ctx, query="PPI 回升利好哪些板块")
    data = json.loads(result)
    print(f"查询结果 found={data.get('found')}, results_count={data.get('results_count')}")
    if data.get('results'):
        for r in data['results']:
            print(f"  [{r['source']}] {r['file']} (score={r['score']})")

    # 测试查询投资框架
    result2 = await query_knowledge_base.on_invoke_tool(ctx, query="供应链瓶颈猎手")
    data2 = json.loads(result2)
    print(f"查询结果 found={data2.get('found')}, results_count={data2.get('results_count')}")
    if data2.get('results'):
        for r in data2['results']:
            print(f"  [{r['source']}] {r['file']} (score={r['score']})")

async def test_web_search():
    print("\n=== 测试联网搜索 ===")
    ctx = make_ctx()
    result = await web_search.on_invoke_tool(ctx, query="2024年中国经济政策", max_results=2)
    data = json.loads(result)
    print(f"搜索成功={data.get('success')}, results={len(data.get('results', []))}")
    if data.get('results'):
        for i, r in enumerate(data['results'][:2]):
            print(f"  [{i+1}] {r[:80]}...")

async def test_deep_think():
    print("\n=== 测试深度思考 ===")
    ctx = make_ctx()
    result = await deep_think.on_invoke_tool(ctx, topic="当前A股新能源板块是否适合加仓", context="宏观处于复苏阶段，新能源政策持续利好")
    data = json.loads(result)
    print(f"思考成功={data.get('success')}, fallback={data.get('fallback', False)}")
    if data.get('analysis'):
        print(f"  分析摘要: {data['analysis'][:150]}...")

async def test_telemetry():
    print("\n=== 测试埋点系统 ===")
    reset_telemetry()
    ctx = make_ctx()

    # 模拟多次调用
    await query_knowledge_base.on_invoke_tool(ctx, query="test1")
    await query_knowledge_base.on_invoke_tool(ctx, query="test2")
    await web_search.on_invoke_tool(ctx, query="test")
    await deep_think.on_invoke_tool(ctx, topic="test")

    telemetry = get_telemetry()
    print(f"埋点数据: {json.dumps(telemetry, ensure_ascii=False, indent=2)}")

    path = save_telemetry(pipeline_id="test-2026-05-29")
    print(f"埋点已保存: {path}")
    print_telemetry_report()

async def main():
    await test_knowledge_base()
    await test_web_search()
    await test_deep_think()
    await test_telemetry()
    print("\n=== 所有工具测试完成 ===")

if __name__ == "__main__":
    asyncio.run(main())
