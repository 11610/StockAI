"""测试 Agents SDK 与 Kimi API 的兼容性"""
import asyncio
import os
from dotenv import load_dotenv

load_dotenv("stockai_v5/.env")

from pydantic import BaseModel
import httpx

# 尝试导入 Agents SDK
try:
    from agents import Agent, Runner, set_default_openai_client, set_tracing_disabled
    from agents import OpenAIChatCompletionsModel
    from openai import AsyncOpenAI
    print("Agents SDK 导入成功")
except Exception as e:
    print(f"导入失败: {e}")
    raise


class MacroOutput(BaseModel):
    direction: str
    position_coeff: float
    macro_score: int
    reasoning: str


async def test_with_openai_client():
    """测试：通过自定义 AsyncOpenAI client（带 User-Agent）"""
    print("\n=== 测试 1: OpenAIChatCompletionsModel + 自定义 AsyncOpenAI ===")

    # 注意：这里不能用 openai 库的默认 client（会覆盖 User-Agent）
    # 但 Agents SDK 可能允许我们传入自定义的 Model 实现
    custom_client = AsyncOpenAI(
        api_key=os.environ.get("KIMI_API_KEY"),
        base_url=os.environ.get("KIMI_BASE_URL"),
        http_client=httpx.AsyncClient(
            headers={"User-Agent": "claude-code/1.0.0"}
        ),
    )
    set_default_openai_client(custom_client)
    set_tracing_disabled(True)

    agent = Agent(
        name="宏观分析师",
        instructions="你是 StockAI 的宏观分析专家。分析当前宏观市场环境。",
        model=OpenAIChatCompletionsModel(
            model=os.environ.get("KIMI_MODEL"),
            openai_client=custom_client,
        ),
        output_type=MacroOutput,
    )

    try:
        result = await Runner.run(agent, "请基于日期 2026-05-29 进行宏观分析")
        print(f"成功！输出: {result.final_output}")
        return True
    except Exception as e:
        print(f"失败: {e}")
        return False


async def test_with_custom_model():
    """测试：自定义 Model 实现，直接用 httpx"""
    print("\n=== 测试 2: 自定义 Model 实现（httpx 直接调用） ===")

    from agents import Model, ModelResponse
    from agents.models._openai_shared import process_simple_usage

    class HttpxKimiModel(Model):
        def __init__(self, model: str, api_key: str, base_url: str):
            self.model = model
            self.api_key = api_key
            self.base_url = base_url.rstrip("/")
            self._client = httpx.AsyncClient(
                headers={"User-Agent": "claude-code/1.0.0"},
                timeout=120,
            )

        async def get_response(self, system_instructions, input, model_settings, tools, output_schema, **kwargs):
            """实现 Model 接口"""
            messages = []
            if system_instructions:
                messages.append({"role": "system", "content": system_instructions})
            # 转换 input 为 messages
            for item in input:
                if hasattr(item, 'content'):
                    messages.append({"role": item.role, "content": item.content})
                elif isinstance(item, dict):
                    messages.append(item)

            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.1,
                "max_tokens": 2048,
            }
            if output_schema:
                payload["response_format"] = {"type": "json_schema", "json_schema": output_schema}

            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }

            url = f"{self.base_url}/chat/completions"
            response = await self._client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()

            content = data["choices"][0]["message"]["content"]
            return ModelResponse(
                output=[{"role": "assistant", "content": content}],
                usage=process_simple_usage(data.get("usage", {})),
                referenceable_id=None,
            )

    model = HttpxKimiModel(
        model=os.environ.get("KIMI_MODEL"),
        api_key=os.environ.get("KIMI_API_KEY"),
        base_url=os.environ.get("KIMI_BASE_URL"),
    )

    agent = Agent(
        name="宏观分析师",
        instructions="你是 StockAI 的宏观分析专家。分析当前宏观市场环境。",
        model=model,
    )

    try:
        result = await Runner.run(agent, "请基于日期 2026-05-29 进行宏观分析")
        print(f"成功！输出: {result.final_output}")
        return True
    except Exception as e:
        print(f"失败: {e}")
        return False


async def main():
    print(f"KIMI_BASE_URL: {os.environ.get('KIMI_BASE_URL')}")
    print(f"KIMI_MODEL: {os.environ.get('KIMI_MODEL')}")
    print(f"KIMI_API_KEY exists: {bool(os.environ.get('KIMI_API_KEY'))}")

    r1 = await test_with_openai_client()
    if not r1:
        print("\n测试 1 失败，尝试测试 2...")
        r2 = await test_with_custom_model()
        if r2:
            print("\n测试 2 成功！建议使用自定义 Model 实现")


if __name__ == "__main__":
    asyncio.run(main())
