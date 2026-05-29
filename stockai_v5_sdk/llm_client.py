"""
LLM 客户端与 Agent 工厂。
统一管理 Agent 创建和配置，支持 Kimi Code、Kimi、OpenAI 等任意 OpenAI 兼容 API。
"""
import os
from typing import List, Optional

from dotenv import load_dotenv
from agents import Agent, OpenAIChatCompletionsModel
from openai import AsyncOpenAI

load_dotenv()


class AgentFactory:
    """
    Agent 工厂：统一管理 Agent 创建和配置。
    支持 Kimi Code、Kimi、OpenAI 等任意 OpenAI 兼容 API。
    """

    def __init__(self):
        self.api_key = os.getenv("KIMI_API_KEY", os.getenv("OPENAI_API_KEY", ""))
        self.base_url = os.getenv("KIMI_BASE_URL", "https://api.kimi.com/coding/v1")
        self.default_model = os.getenv("KIMI_MODEL", os.getenv("DEFAULT_MODEL", "kimi-for-coding"))
        self.audit_model = os.getenv("AUDIT_MODEL", "claude-opus-4-7")

        self.client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
        )

        self.model = OpenAIChatCompletionsModel(
            model=self.default_model,
            openai_client=self.client,
        )

    def create_agent(
        self,
        name: str,
        instructions: str,
        tools: Optional[List] = None,
        model_name: Optional[str] = None,
    ) -> Agent:
        """创建标准 Agent"""
        selected_model = OpenAIChatCompletionsModel(
            model=model_name or self.default_model,
            openai_client=self.client,
        )

        return Agent(
            name=name,
            instructions=instructions,
            tools=tools or [],
            model=selected_model,
        )

    def create_audit_agent(self, name: str, instructions: str) -> Agent:
        """创建审核 Agent（使用更强的模型）"""
        return self.create_agent(
            name=name,
            instructions=instructions,
            model_name=self.audit_model,
        )


# 全局工厂实例
factory = AgentFactory()
