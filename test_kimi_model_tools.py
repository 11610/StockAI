"""TDD 测试：KimiModel + Tool Calling"""
import asyncio
import json
import os
from dotenv import load_dotenv

load_dotenv("stockai_v5/.env")

from agents.models.interface import Model, ModelTracing
from agents.items import ModelResponse
from agents.model_settings import ModelSettings
from agents.tool import FunctionTool, ToolContext
from openai.types.responses import ResponseOutputMessage, ResponseOutputText, ResponseFunctionToolCall
from anthropic import AsyncAnthropic
from typing import Optional
import uuid


class KimiModelWithTools(Model):
    """KimiModel 完整实现（支持 Tool Calling）"""

    def __init__(self, api_key=None, base_url=None, model=None):
        self._api_key = api_key or os.environ.get("KIMI_API_KEY")
        self._base_url = (base_url or "https://api.kimi.com/coding/").rstrip("/") + "/"
        self._model = model or os.environ.get("KIMI_MODEL", "kimi-for-coding")
        self._client: Optional[AsyncAnthropic] = None

    def _get_client(self) -> AsyncAnthropic:
        if self._client is None:
            self._client = AsyncAnthropic(api_key=self._api_key, base_url=self._base_url)
        return self._client

    def _convert_tools(self, tools: list) -> list[dict]:
        """将 Agents SDK Tool 转换为 anthropic 格式"""
        anthropic_tools = []
        for tool in tools:
            if hasattr(tool, "name") and hasattr(tool, "description") and hasattr(tool, "params_json_schema"):
                anthropic_tools.append({
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.params_json_schema,
                })
        return anthropic_tools

    def _convert_input_item_to_anthropic(self, item) -> Optional[dict]:
        """将 Agents SDK input item 转换为 anthropic 消息格式"""
        if isinstance(item, dict):
            item_type = item.get("type")
            role = item.get("role", "user")

            # function_call (tool_use)
            if item_type == "function_call":
                return None  # tool_use 应该作为 assistant content 的一部分

            # function_call_output (tool_result)
            if item_type == "function_call_output":
                tool_use_id = item.get("call_id") or item.get("id")
                output = item.get("output", "")
                return {
                    "role": "user",
                    "content": [{
                        "type": "tool_result",
                        "tool_use_id": tool_use_id,
                        "content": str(output),
                    }]
                }

            # 普通消息
            content = item.get("content")
            if isinstance(content, list):
                # content 是列表（包含 output_text blocks）
                blocks = []
                for c in content:
                    if isinstance(c, dict):
                        if c.get("type") == "output_text":
                            blocks.append({"type": "text", "text": c.get("text", "")})
                        elif c.get("type") == "function_call":
                            # 将 function_call 转换为 tool_use
                            blocks.append({
                                "type": "tool_use",
                                "id": c.get("id") or c.get("call_id"),
                                "name": c.get("name"),
                                "input": json.loads(c.get("arguments", "{}")),
                            })
                if blocks:
                    return {"role": role, "content": blocks}
            elif content:
                return {"role": role, "content": str(content)}

        elif hasattr(item, "role") and hasattr(item, "content"):
            return {"role": item.role, "content": item.content}

        return None

    def _extract_json(self, text: str) -> str:
        """从 markdown 代码块中提取 JSON"""
        import re
        text = text.strip()
        match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
        if match:
            return match.group(1).strip()
        match = re.search(r"(\{.*\})", text, re.DOTALL)
        if match:
            return match.group(1).strip()
        return text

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
    ) -> ModelResponse:
        from agents.usage import Usage
        from openai.types.responses.response_usage import InputTokensDetails, OutputTokensDetails

        if not self._api_key:
            raise RuntimeError("KIMI_API_KEY 未设置")

        # 转换 input 为 anthropic 消息格式
        messages = []
        user_content = ""

        if isinstance(input, str):
            user_content = input
            messages.append({"role": "user", "content": input})
        elif isinstance(input, list):
            i = 0
            while i < len(input):
                item = input[i]

                # 独立 function_call → 合并到前一条 assistant message
                if isinstance(item, dict) and item.get("type") == "function_call":
                    if messages and messages[-1].get("role") == "assistant":
                        if not isinstance(messages[-1]["content"], list):
                            messages[-1]["content"] = [{"type": "text", "text": str(messages[-1]["content"])}]
                        messages[-1]["content"].append({
                            "type": "tool_use",
                            "id": item.get("id") or item.get("call_id"),
                            "name": item.get("name"),
                            "input": json.loads(item.get("arguments", "{}")),
                        })
                    i += 1
                    continue

                # 独立 function_call_output → tool_result user message
                if isinstance(item, dict) and item.get("type") == "function_call_output":
                    messages.append({
                        "role": "user",
                        "content": [{
                            "type": "tool_result",
                            "tool_use_id": item.get("call_id") or item.get("id"),
                            "content": str(item.get("output", "")),
                        }]
                    })
                    i += 1
                    continue

                # 普通消息转换
                converted = self._convert_input_item_to_anthropic(item)
                if converted:
                    messages.append(converted)
                i += 1

            if messages:
                last = messages[-1]
                if isinstance(last.get("content"), str):
                    user_content = last["content"]
                elif isinstance(last.get("content"), list):
                    texts = [c.get("text", "") for c in last["content"] if isinstance(c, dict) and c.get("type") == "text"]
                    user_content = "\n".join(texts)

        # 转换 tools
        anthropic_tools = self._convert_tools(tools) if tools else []

        # 调用 anthropic
        client = self._get_client()
        try:
            response = await client.messages.create(
                model=self._model,
                max_tokens=model_settings.max_tokens or 2048,
                system=system_instructions or "",
                messages=messages,
                temperature=model_settings.temperature if model_settings.temperature is not None else 0.3,
                tools=anthropic_tools or None,
                tool_choice={"type": "auto"} if anthropic_tools else None,
            )
        except Exception as e:
            raise RuntimeError(f"Kimi API 调用失败: {e}") from e

        # 解析响应中的 content
        output_items = []
        text_parts = []

        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                # 将 anthropic tool_use 转换为 OpenAI 格式
                tool_call = ResponseFunctionToolCall(
                    id=block.id,
                    type="function_call",
                    name=block.name,
                    arguments=json.dumps(block.input),
                    call_id=block.id,
                    namespace=None,
                    status="completed",
                )
                output_items.append(tool_call)

        # 构造文本消息（如果有文本内容）
        if text_parts:
            combined_text = "\n".join(text_parts)
            # 去除 markdown 代码块
            combined_text = self._extract_json(combined_text)

            text_item = ResponseOutputText(
                text=combined_text,
                type="output_text",
                annotations=[],
                logprobs=None,
            )
            msg = ResponseOutputMessage(
                id=str(uuid.uuid4()),
                type="message",
                role="assistant",
                content=[text_item],
                status="completed",
                phase="final_answer",
            )
            output_items.insert(0, msg)

        # 估算 token usage
        input_text = user_content
        output_text = "\n".join(text_parts)
        input_tokens = len(input_text) // 4
        output_tokens = len(output_text) // 4

        return ModelResponse(
            output=output_items,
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
        async def _empty():
            return
            yield
        return _empty()


# ==== 定义 search_stock Tool ====

async def search_stock_impl(ctx: ToolContext, code: str) -> str:
    """查询股票实时行情"""
    # Mock 实现（实际应调用真实数据源）
    mock_data = {
        "000001": {"name": "平安银行", "price": 12.58, "change": "+1.2%"},
        "600036": {"name": "招商银行", "price": 35.20, "change": "-0.5%"},
    }
    data = mock_data.get(code, {"name": "未知", "price": 0, "change": "0%"})
    return json.dumps(data, ensure_ascii=False)


search_stock_tool = FunctionTool(
    name="search_stock",
    description="查询指定股票代码的实时行情。参数：code（6位股票代码）",
    params_json_schema={
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "6位股票代码，如000001"},
        },
        "required": ["code"],
    },
    on_invoke_tool=search_stock_impl,
)


# ==== 测试 ====

async def test_tool_calling():
    """测试：Agent 调用 search_stock Tool"""
    print("=== 测试：Tool Calling ===")

    from agents import Agent, Runner, set_tracing_disabled

    set_tracing_disabled(True)

    model = KimiModelWithTools()
    agent = Agent(
        name="股票分析师",
        instructions="你是一个股票分析助手。当用户询问股票行情时，使用 search_stock 工具查询。",
        model=model,
        tools=[search_stock_tool],
    )

    try:
        result = await Runner.run(agent, "查询股票 000001 的行情")
        print(f"Runner 完成！final_output: {result.final_output}")
        print(f"输出类型: {type(result.final_output)}")
        return True
    except Exception as e:
        print(f"失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_model_with_tools_direct():
    """直接测试 KimiModelWithTools.get_response"""
    print("\n=== 测试：直接调用 get_response（含 tools）===")

    model = KimiModelWithTools()
    result = await model.get_response(
        system_instructions="你是一个助手，可以使用 search_stock 工具查询股票。",
        input="查询股票 000001 的行情",
        model_settings=ModelSettings(max_tokens=500, temperature=0.3),
        tools=[search_stock_tool],
        output_schema=None,
        handoffs=[],
        tracing=ModelTracing.DISABLED,
    )

    print(f"输出项数: {len(result.output)}")
    for i, item in enumerate(result.output):
        print(f"  [{i}] {type(item).__name__}")
        if isinstance(item, ResponseOutputMessage):
            from agents.items import ItemHelpers
            text = ItemHelpers.extract_last_text(item)
            print(f"      文本: {text[:100]}...")
        elif isinstance(item, ResponseFunctionToolCall):
            print(f"      工具调用: {item.name}({item.arguments})")

    # 检查是否有 tool call
    has_tool_call = any(isinstance(item, ResponseFunctionToolCall) for item in result.output)
    print(f"包含 tool call: {has_tool_call}")
    return has_tool_call


async def main():
    print(f"KIMI_MODEL: {os.environ.get('KIMI_MODEL')}")
    print(f"KIMI_API_KEY exists: {bool(os.environ.get('KIMI_API_KEY'))}")

    r1 = await test_model_with_tools_direct()
    if r1:
        print("\n直接调用测试通过！")

    r2 = await test_tool_calling()

    if r1 and r2:
        print("\n=== 所有 Tool Calling 测试通过！===")
    else:
        print("\n=== 部分测试失败 ===")


if __name__ == "__main__":
    asyncio.run(main())
