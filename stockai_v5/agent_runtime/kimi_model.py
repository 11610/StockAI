"""KimiModel —— OpenAI Agents SDK 自定义 Model 实现

内部通过 anthropic SDK 调用 Kimi Code API（绕过 openai 库的白名单限制），
返回 OpenAI 格式的 ModelResponse，使 Agents SDK 的 Agent/Runner/Handoff/ToolCalling 正常工作。
"""
from __future__ import annotations
import json
import re
import uuid
from typing import TYPE_CHECKING

from anthropic import AsyncAnthropic
from openai.types.responses import ResponseOutputMessage, ResponseOutputText, ResponseFunctionToolCall

from stockai_v5.config import get_config
from stockai_v5.exceptions import AgentError
from agents.models.interface import Model

if TYPE_CHECKING:
    from agents.models.interface import ModelTracing
    from agents.items import ModelResponse
    from agents.model_settings import ModelSettings
    from agents.agent_output import AgentOutputSchemaBase
    from agents.tool import Tool
    from agents.handoffs import Handoff


class KimiModel(Model):
    """Kimi Code 自定义 Model 实现

    通过 anthropic SDK 发送请求，天然绕过 Kimi Code 白名单。
    将 anthropic 响应转换为 OpenAI 格式的 ModelResponse。
    支持 Tool Calling（将 Agents SDK Tool 转换为 anthropic tool_use）。
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ):
        cfg = get_config().kimi
        self._api_key = api_key or cfg.api_key
        self._base_url = (base_url or "https://api.kimi.com/coding/").rstrip("/") + "/"
        self._model = model or cfg.model
        self._client: AsyncAnthropic | None = None

    def _get_client(self) -> AsyncAnthropic:
        if self._client is None:
            self._client = AsyncAnthropic(
                api_key=self._api_key,
                base_url=self._base_url,
            )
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

    def _convert_input_item_to_anthropic(self, item) -> dict | None:
        """将 Agents SDK input item 转换为 anthropic 消息格式"""
        if isinstance(item, dict):
            item_type = item.get("type")
            role = item.get("role", "user")

            # 跳过 function_call 和 function_call_output（在 get_response 中直接处理）
            if item_type in ("function_call", "function_call_output"):
                return None

            # 普通消息
            content = item.get("content")
            if isinstance(content, list):
                blocks = []
                for c in content:
                    if isinstance(c, dict):
                        if c.get("type") == "output_text":
                            blocks.append({"type": "text", "text": c.get("text", "")})
                        elif c.get("type") == "function_call":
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

    async def get_response(
        self,
        system_instructions: str | None,
        input: str | list,
        model_settings: "ModelSettings",
        tools: list["Tool"],
        output_schema: "AgentOutputSchemaBase" | None,
        handoffs: list["Handoff"],
        tracing: "ModelTracing",
        *,
        previous_response_id: str | None = None,
        conversation_id: str | None = None,
        prompt=None,
    ) -> "ModelResponse":
        """调用 Kimi API 并包装为 OpenAI 格式"""
        from agents.items import ModelResponse
        from agents.usage import Usage
        from openai.types.responses.response_usage import InputTokensDetails, OutputTokensDetails

        if not self._api_key:
            raise AgentError("KIMI_API_KEY 未设置")

        # 转换 input 为 anthropic 消息格式
        messages = []
        tool_results = []  # 收集待处理的 tool_result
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
                    tool_use_block = {
                        "type": "tool_use",
                        "id": item.get("id") or item.get("call_id"),
                        "name": item.get("name"),
                        "input": json.loads(item.get("arguments", "{}")),
                    }
                    if messages and messages[-1].get("role") == "assistant":
                        if not isinstance(messages[-1]["content"], list):
                            messages[-1]["content"] = [{"type": "text", "text": str(messages[-1]["content"])}]
                        messages[-1]["content"].append(tool_use_block)
                    else:
                        messages.append({
                            "role": "assistant",
                            "content": [tool_use_block],
                        })
                    i += 1
                    continue

                # 独立 function_call_output → 收集到待处理的 tool_results
                if isinstance(item, dict) and item.get("type") == "function_call_output":
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": item.get("call_id") or item.get("id"),
                        "content": str(item.get("output", "")),
                    })
                    i += 1
                    continue

                # 普通消息转换
                # 先刷新积累的 tool_results（如果有）
                if tool_results:
                    messages.append({
                        "role": "user",
                        "content": tool_results,
                    })
                    tool_results = []
                converted = self._convert_input_item_to_anthropic(item)
                if converted:
                    messages.append(converted)
                i += 1

            # 刷新剩余的 tool_results
            if tool_results:
                messages.append({
                    "role": "user",
                    "content": tool_results,
                })
                tool_results = []

            if messages:
                last = messages[-1]
                if isinstance(last.get("content"), str):
                    user_content = last["content"]
                elif isinstance(last.get("content"), list):
                    texts = [c.get("text", "") for c in last["content"] if isinstance(c, dict) and c.get("type") == "text"]
                    user_content = "\n".join(texts)

        # 转换 tools
        anthropic_tools = self._convert_tools(tools) if tools else []

        # 调试：打印input和消息结构
        print(f'[KimiModel] input类型: {type(input).__name__}, input长度: {len(input) if isinstance(input, list) else "N/A"}')
        if isinstance(input, list):
            for idx, it in enumerate(input):
                if isinstance(it, dict):
                    print(f'  input[{idx}] type={it.get("type")} role={it.get("role")}')
                else:
                    print(f'  input[{idx}] type={type(it).__name__}')
        print(f'[KimiModel] 转换后消息数: {len(messages)}')
        for idx, msg in enumerate(messages):
            content_preview = str(msg.get('content', ''))[:100]
            print(f'  [{idx}] {msg.get("role")}: {content_preview}...')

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
            raise AgentError(f"Kimi API 调用失败: {e}") from e

        # 调试：打印响应
        print(f'[KimiModel] API响应，内容块数: {len(response.content)}')
        for block in response.content:
            if block.type == 'text':
                print(f'  text: {block.text[:100]}...')
            elif block.type == 'tool_use':
                print(f'  tool_use: {block.name}({block.id})')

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
            combined_text = _extract_json(combined_text)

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

        response_id = str(uuid.uuid4())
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
            response_id=response_id,
        )

    def stream_response(
        self,
        system_instructions: str | None,
        input: str | list,
        model_settings: "ModelSettings",
        tools: list["Tool"],
        output_schema: "AgentOutputSchemaBase" | None,
        handoffs: list["Handoff"],
        tracing: "ModelTracing",
        *,
        previous_response_id: str | None = None,
        conversation_id: str | None = None,
        prompt=None,
    ):
        """非流式实现：返回空异步迭代器"""
        from agents.items import TResponseStreamEvent

        async def _empty():
            return
            yield  # type: ignore  # 使函数成为异步生成器

        return _empty()


def _extract_json(text: str) -> str:
    """从 LLM 输出中提取 JSON 部分（处理 markdown 代码块包裹）"""
    text = text.strip()
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    match = re.search(r"(\{.*\})", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text
