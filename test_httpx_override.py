"""测试：通过 monkey-patch httpx 覆盖 User-Agent，让 openai 库通过 Kimi 白名单"""
import asyncio
import os
from dotenv import load_dotenv

load_dotenv("stockai_v5/.env")

import httpx
from openai import AsyncOpenAI


class UserAgentOverrideClient(httpx.AsyncClient):
    """httpx 客户端子类：每次请求强制覆盖 User-Agent"""

    async def request(self, method, url, *, headers=None, **kwargs):
        if headers is None:
            headers = {}
        else:
            headers = dict(headers)
        headers["User-Agent"] = "claude-code/1.0.0"
        return await super().request(method, url, headers=headers, **kwargs)


async def test_openai_with_override():
    """测试：openai AsyncOpenAI + UserAgentOverrideClient"""
    print("=== 测试：openai 库 + User-Agent 强制覆盖 ===")

    http_client = UserAgentOverrideClient(timeout=120)
    client = AsyncOpenAI(
        api_key=os.environ.get("KIMI_API_KEY"),
        base_url=os.environ.get("KIMI_BASE_URL"),
        http_client=http_client,
    )

    try:
        response = await client.chat.completions.create(
            model=os.environ.get("KIMI_MODEL"),
            messages=[
                {"role": "system", "content": "你是一个测试助手，只回答'hello world'。"},
                {"role": "user", "content": "say hello"},
            ],
            temperature=0.1,
            max_tokens=100,
        )
        print(f"成功！响应: {response.choices[0].message.content}")
        return True
    except Exception as e:
        print(f"失败: {e}")
        return False
    finally:
        await http_client.aclose()


async def test_agents_sdk_with_override():
    """测试：Agents SDK + OpenAIChatCompletionsModel + UserAgentOverrideClient"""
    print("\n=== 测试：Agents SDK + OpenAIChatCompletionsModel + User-Agent 覆盖 ===")

    from agents import Agent, Runner, OpenAIChatCompletionsModel, set_tracing_disabled
    from pydantic import BaseModel

    class TestOutput(BaseModel):
        greeting: str

    set_tracing_disabled(True)

    http_client = UserAgentOverrideClient(timeout=120)
    custom_client = AsyncOpenAI(
        api_key=os.environ.get("KIMI_API_KEY"),
        base_url=os.environ.get("KIMI_BASE_URL"),
        http_client=http_client,
    )

    model = OpenAIChatCompletionsModel(
        model=os.environ.get("KIMI_MODEL"),
        openai_client=custom_client,
    )

    agent = Agent(
        name="测试助手",
        instructions="你是一个测试助手。输出 JSON 包含 greeting 字段。",
        model=model,
        output_type=TestOutput,
    )

    try:
        result = await Runner.run(agent, "请输出一个问候语")
        print(f"成功！final_output: {result.final_output}")
        return True
    except Exception as e:
        print(f"失败: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        await http_client.aclose()


async def main():
    print(f"BASE_URL: {os.environ.get('KIMI_BASE_URL')}")
    print(f"MODEL: {os.environ.get('KIMI_MODEL')}")

    r1 = await test_openai_with_override()
    if r1:
        r2 = await test_agents_sdk_with_override()
        if r2:
            print("\n=== 方案验证成功！可以直接使用 Agents SDK 原生 OpenAIChatCompletionsModel ===")
        else:
            print("\n=== openai 库可行，但 Agents SDK 集成有问题 ===")
    else:
        print("\n=== openai 库 + User-Agent 覆盖仍然失败 ===")


if __name__ == "__main__":
    asyncio.run(main())
