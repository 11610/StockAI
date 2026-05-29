"""API 连接测试器 —— 启动前验证配置是否有效"""
from __future__ import annotations
import asyncio
from typing import Dict, Any, Optional

from stockai_v5.config import get_config
from stockai_v5.exceptions import AgentError


class ConnectionTester:
    """测试 LLM API 连接是否可用"""

    @staticmethod
    async def test(
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 10.0,
    ) -> Dict[str, Any]:
        """
        测试 API 连接。

        Returns:
            {
                "ok": bool,
                "status_code": int | None,
                "error": str | None,
                "model_available": bool,
                "suggestion": str,
            }
        """
        cfg = get_config().kimi
        api_key = api_key or cfg.api_key
        base_url = base_url or cfg.base_url
        model = model or cfg.model

        if not api_key:
            return {
                "ok": False,
                "status_code": None,
                "error": "API Key 未设置",
                "model_available": False,
                "suggestion": "请复制 stockai_v5/.env.example 为 .env 并填入 KIMI_API_KEY",
            }

        if not base_url:
            return {
                "ok": False,
                "status_code": None,
                "error": "Base URL 未设置",
                "model_available": False,
                "suggestion": "请在 .env 中设置 KIMI_BASE_URL",
            }

        try:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(
                api_key=api_key,
                base_url=base_url,
                timeout=timeout,
            )
            response = await client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": "hi"}],
                max_tokens=5,
            )
            return {
                "ok": True,
                "status_code": 200,
                "error": None,
                "model_available": True,
                "suggestion": "配置正确，可以正常运行",
            }

        except Exception as e:
            error_str = str(e).lower()
            status_code = _extract_status_code(e)

            suggestion = _build_suggestion(status_code, error_str, base_url)

            return {
                "ok": False,
                "status_code": status_code,
                "error": str(e)[:500],
                "model_available": False,
                "suggestion": suggestion,
            }


def _extract_status_code(e: Exception) -> Optional[int]:
    """从异常中提取 HTTP 状态码"""
    if hasattr(e, "status_code"):
        return e.status_code
    # openai 旧版错误对象
    if hasattr(e, "http_status"):
        return e.http_status
    return None


def _build_suggestion(status_code: Optional[int], error_str: str, base_url: str) -> str:
    """根据错误类型给出建议"""
    if status_code == 401 or "authentication" in error_str or "auth" in error_str:
        return "API Key 无效或过期，请检查 KIMI_API_KEY 是否正确。Moonshot 官方 Key 应从 platform.moonshot.cn 获取"

    if status_code == 404 or "not found" in error_str:
        if "kimi.com" in base_url and "moonshot.cn" not in base_url:
            return f"Base URL '{base_url}' 返回 404，可能路径错误。Moonshot 官方地址是 https://api.moonshot.cn/v1"
        return f"Base URL '{base_url}' 返回 404，请确认路径是否正确（通常应为 https://xxx.com/v1）"

    if status_code == 429 or "rate limit" in error_str:
        return "请求频率过高，请稍后重试"

    if "connection" in error_str or "connect" in error_str or "timeout" in error_str:
        return f"无法连接到 {base_url}，请检查网络或 URL 是否正确"

    if "model" in error_str:
        return "模型名称可能不正确，Moonshot 官方模型: moonshot-v1-8k / moonshot-v1-32k / moonshot-v1-128k"

    return f"未知错误: {error_str[:100]}... 请检查网络连接和 API 配置"
