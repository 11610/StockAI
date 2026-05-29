"""TDD 测试：KimiModel（Agents SDK 自定义 Model 实现）"""
import asyncio
import os
from dotenv import load_dotenv

load_dotenv("stockai_v5/.env")

from agents.models.interface import Model, ModelTracing
from agents.items import ModelResponse, ItemHelpers
from agents.model_settings import ModelSettings
from openai.types.responses import ResponseOutputMessage, ResponseOutputText


# 先定义 KimiModel（最小实现，用于测试）
from anthropic import AsyncAnthropic
import uuid


class KimiModel(Model):
    """最小 KimiModel 实现（测试用）"""

    def __init__(self, api_key=None, base_url=None, model=None):
        self._api_key = api_key or os.environ.get("KIMI_API_KEY")
        self._base_url = (base_url or "https://api.kimi.com/coding/").rstrip("/") + "/"
        self._model = model or os.environ.get("KIMI_MODEL", "kimi-for-coding")
        self._client = AsyncAnthropic(api_key=self._api_key, base_url=self._base_url)

    async def get_response(
        self,
        system_instructions,
        input,
        model_settings,
        tools,
        output_schema,
        handoffs,
        tracing,
        *,
        previous_response_id=None,
        conversation_id=None,
        prompt=None,
    ):
        """调用 Kimi API 并包装为 OpenAI 格式"""
        from agents.usage import Usage
        from openai.types.responses.response_usage import InputTokensDetails, OutputTokensDetails

        # 提取 user message
        user_content = ""
        if isinstance(input, str):
            user_content = input
        elif isinstance(input, list) and len(input) > 0:
            last = input[-1]
            if isinstance(last, dict):
                user_content = last.get("content", "")
            elif hasattr(last, "content"):
                user_content = last.content

        # 调用 anthropic
        response = await self._client.messages.create(
            model=self._model,
            max_tokens=model_settings.max_tokens or 2048,
            system=system_instructions or "",
            messages=[{"role": "user", "content": user_content}],
            temperature=model_settings.temperature if model_settings.temperature is not None else 0.3,
        )

        raw_text = response.content[0].text if response.content else ""

        # 提取纯 JSON（去除 markdown 代码块包裹）
        import re
        text = raw_text.strip()
        # 尝试匹配 ```json ... ```
        match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
        if match:
            text = match.group(1).strip()
        # 尝试匹配第一个 { ... }
        else:
            match = re.search(r"(\{.*\})", text, re.DOTALL)
            if match:
                text = match.group(1).strip()

        # 构造 OpenAI 格式输出
        text_item = ResponseOutputText(text=text, type="output_text", annotations=[], logprobs=None)
        msg = ResponseOutputMessage(
            id=str(uuid.uuid4()),
            type="message",
            role="assistant",
            content=[text_item],
            status="completed",
            phase="final_answer",
        )

        # 估算 token usage
        input_tokens = len(user_content) // 4
        output_tokens = len(text) // 4

        return ModelResponse(
            output=[msg],
            usage=Usage(
                requests=1,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
                input_tokens_details=InputTokensDetails(cached_tokens=0),
                output_tokens_details=OutputTokensDetails(reasoning_tokens=0),
            ),
            response_id=None,
        )

    def stream_response(self, *args, **kwargs):
        """非流式实现"""
        # 返回空异步迭代器
        async def _empty():
            return
            yield  # 使函数成为异步生成器
        return _empty()


async def test_model_instantiation():
    """测试：KimiModel 可以实例化"""
    print("=== 测试 1: 实例化 ===")
    model = KimiModel()
    assert isinstance(model, Model)
    print("通过")


async def test_get_response_returns_model_response():
    """测试：get_response 返回 ModelResponse"""
    print("\n=== 测试 2: get_response 返回 ModelResponse ===")
    model = KimiModel()
    result = await model.get_response(
        system_instructions="你是一个测试助手，只回答'hello world'。",
        input="say hello",
        model_settings=ModelSettings(max_tokens=100, temperature=0.1),
        tools=[],
        output_schema=None,
        handoffs=[],
        tracing=ModelTracing.DISABLED,
    )
    assert isinstance(result, ModelResponse)
    print(f"通过，返回类型: {type(result).__name__}")


async def test_output_contains_message():
    """测试：output 包含 ResponseOutputMessage"""
    print("\n=== 测试 3: output 包含 ResponseOutputMessage ===")
    model = KimiModel()
    result = await model.get_response(
        system_instructions="你是一个测试助手，只回答'hello world'。",
        input="say hello",
        model_settings=ModelSettings(max_tokens=100, temperature=0.1),
        tools=[],
        output_schema=None,
        handoffs=[],
        tracing=ModelTracing.DISABLED,
    )
    assert len(result.output) > 0
    assert isinstance(result.output[0], ResponseOutputMessage)
    print(f"通过，output[0] 类型: {type(result.output[0]).__name__}")


async def test_text_extraction():
    """测试：可以提取文本内容"""
    print("\n=== 测试 4: 文本提取 ===")
    model = KimiModel()
    result = await model.get_response(
        system_instructions="你是一个测试助手，只回答'hello world'。",
        input="say hello",
        model_settings=ModelSettings(max_tokens=100, temperature=0.1),
        tools=[],
        output_schema=None,
        handoffs=[],
        tracing=ModelTracing.DISABLED,
    )
    text = ItemHelpers.extract_last_text(result.output[0])
    assert text is not None
    print(f"通过，提取文本: '{text[:50]}...'")


async def main():
    print("KIMI_MODEL:", os.environ.get("KIMI_MODEL"))
    print("KIMI_API_KEY exists:", bool(os.environ.get("KIMI_API_KEY")))

    await test_model_instantiation()
    await test_get_response_returns_model_response()
    await test_output_contains_message()
    await test_text_extraction()

    print("\n=== 所有测试通过！KimiModel 实现正确 ===")


if __name__ == "__main__":
    asyncio.run(main())
