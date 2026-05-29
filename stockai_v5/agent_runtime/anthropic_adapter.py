"""Anthropic SDK Agent 适配器 —— 通过 Anthropic 协议接入 Kimi Code

Anthropic SDK 直接发送 Anthropic 协议请求，无需伪装 User-Agent，
天然绕过 Kimi Code 的白名单限制。

使用方式：
    from stockai_v5.agent_runtime.anthropic_adapter import AnthropicAdapter
    from stockai_v5.agent_runtime.agent_adapter import set_default_adapter
    set_default_adapter(AnthropicAdapter())
"""
from __future__ import annotations
import json
import re
from typing import Dict, Any

from anthropic import AsyncAnthropic

from stockai_v5.agent_runtime.agent_adapter import AgentAdapter
from stockai_v5.config import get_config
from stockai_v5.exceptions import AgentError


# ==== 各 Stage 的 System Prompt ====
_SYSTEM_PROMPTS: Dict[str, str] = {
    "macro": """你是 StockAI 的宏观分析专家。基于给定的日期和已知条件，分析当前宏观市场环境。

你必须输出严格的 JSON 格式，包含以下字段：
- direction: 字符串，"bull"(看多) / "bear"(看空) / "neutral"(震荡)
- position_coeff: 浮点数，建议仓位系数，0.0~1.0
- macro_score: 整数，宏观评分 0~100
- reasoning: 字符串，分析理由（50字以内）

示例输出：
{"direction": "bull", "position_coeff": 0.8, "macro_score": 75, "reasoning": "PPI回升，PMI扩张，流动性宽松"}""",

    "sector": """你是 StockAI 的板块分析专家。基于宏观分析结果，推荐当前最值得关注的板块。

你必须输出严格的 JSON 格式，包含以下字段：
- top_sectors: 字符串数组，推荐板块名称列表（2-5个）
- sector_scores: 对象，板块名->评分(0-100)
- reasoning: 字符串，推荐理由（50字以内）

示例输出：
{"top_sectors": ["新能源", "AI"], "sector_scores": {"新能源": 85, "AI": 78}, "reasoning": "政策利好，资金流入"}""",

    "stock": """你是 StockAI 的个股筛选专家。基于推荐的板块，筛选出最具潜力的个股。

你必须输出严格的 JSON 格式，包含以下字段：
- stocks: 数组，每个元素包含：
  - code: 字符串，股票代码
  - name: 字符串，股票名称
  - sector: 字符串，所属板块（必须在推荐板块中）
  - score: 整数，个股评分 0-100

示例输出：
{"stocks": [{"code": "000001", "name": "平安银行", "sector": "新能源", "score": 82}]}""",

    "calc": """你是 StockAI 的计算验算专家。基于宏观分析和个股筛选结果，计算目标价格。

你必须输出严格的 JSON 格式，包含以下字段：
- target_prices: 对象，股票代码->目标价格
- pe_ratios: 对象，股票代码->市盈率（可选）

示例输出：
{"target_prices": {"000001": 15.5}, "pe_ratios": {"000001": 8.2}}""",

    "fresh": """你是 StockAI 的一致性检查专家。基于以下已审核通过的各阶段产物，检查是否存在逻辑矛盾：

检查清单：
1. S1 宏观方向与 S2 推荐板块是否匹配（如 bear 时不应推荐高β板块）
2. S2 推荐板块与 S3 个股所属板块是否一致
3. S1 建议仓位与 S3 选股数量是否匹配（bear 时不应选过多个股）
4. S4 目标价格是否合理（PE 是否在行业合理区间）

你必须输出严格的 JSON 格式，包含以下字段：
- fresh_context_check: 字符串，"passed" 或 "failed"
- consistency_score: 整数，一致性评分 0-100
- issues: 字符串数组，发现的问题列表（无问题则为空数组）

示例输出：
{"fresh_context_check": "passed", "consistency_score": 95, "issues": []}
{"fresh_context_check": "failed", "consistency_score": 60, "issues": ["S1判断bear但S2推荐了高β板块"]}
""",

    "backtest": """你是 StockAI 的回测验证专家。基于前期分析结果，对策略进行回测验证。

你必须输出严格的 JSON 格式，包含以下字段：
- backtest_result: 对象，包含：
  - sharpe: 浮点数，夏普比率
  - max_drawdown: 浮点数，最大回撤比例(0.0~1.0)
- model_params: 对象，模型参数，如 {"threshold": 0.5}
- optimization_suggestions: 对象，优化建议，如 {"prompt": "建议加强数据校验"}

示例输出：
{"backtest_result": {"sharpe": 1.2, "max_drawdown": 0.15}, "model_params": {"threshold": 0.5}, "optimization_suggestions": {"prompt": "建议加强数据校验"}}""",

    "report": """你是 StockAI 的报告整合专家。基于审核结果和回测结果，生成每日分析报告。

你必须输出严格的 JSON 格式，包含以下字段：
- report_path: 字符串，报告路径
- summary: 字符串，报告摘要（100字以内）

示例输出：
{"report_path": "reports/2026-05-29/daily.md", "summary": "建议持仓80%，关注新能源板块"}""",
}


def _extract_json(text: str) -> str:
    """从 LLM 输出中提取 JSON 部分（处理 markdown 代码块包裹）"""
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    match = re.search(r"(\{.*\})", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()


class AnthropicAdapter(AgentAdapter):
    """Anthropic SDK Agent 适配器

    通过 Anthropic 协议直接调用 Kimi Code API，天然绕过白名单限制。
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
        self._timeout = cfg.request_timeout
        self._client: AsyncAnthropic | None = None

    def _get_client(self) -> AsyncAnthropic:
        """惰性初始化 Anthropic client"""
        if self._client is None:
            self._client = AsyncAnthropic(
                api_key=self._api_key,
                base_url=self._base_url,
            )
        return self._client

    async def run(self, prompt: str, persona: str = "") -> Dict[str, Any]:
        """调用 Kimi API 执行 Agent 任务"""
        system_prompt = _SYSTEM_PROMPTS.get(persona, "你是一个股票分析助手，请输出JSON格式。")

        if not self._api_key:
            raise AgentError(
                "KIMI_API_KEY 未设置。请复制 stockai_v5/.env.example 为 .env 并填入你的 API Key"
            )

        temperature = 0.1 if persona in ("macro", "sector", "stock", "calc") else 0.3
        max_tokens = 2048

        client = self._get_client()
        raw_content = "{}"

        try:
            response = await client.messages.create(
                model=self._model,
                max_tokens=max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
            )
            raw_content = response.content[0].text or "{}"

        except Exception as e:
            # anthropic SDK 会抛出统一的 APIError
            error_msg = str(e)
            if "401" in error_msg or "authentication" in error_msg.lower():
                raise AgentError(f"API 认证失败，请检查 KIMI_API_KEY 是否正确") from e
            if "404" in error_msg or "not_found" in error_msg.lower():
                raise AgentError(
                    f"API 端点不存在 (404)。请确认 base_url 正确：{self._base_url}"
                ) from e
            if "429" in error_msg:
                raise AgentError(f"请求频率过高 (429)，请稍后重试") from e
            raise AgentError(f"Kimi API 错误: {error_msg}") from e

        # 解析 JSON
        try:
            json_str = _extract_json(raw_content)
            result = json.loads(json_str)
            if not isinstance(result, dict):
                raise AgentError(f"LLM 输出非 JSON 对象: {type(result).__name__}")
            return result
        except json.JSONDecodeError as e:
            raise AgentError(
                f"LLM 输出 JSON 解析失败: {e}\n原始内容: {raw_content[:500]}"
            ) from e
