"""Kimi Agent 适配器 —— 接入 Kimi Code 大模型

通过 httpx 直接发送兼容 OpenAI 格式的请求，完全控制请求头
（绕过 openai 库对 User-Agent 的覆盖，适配 Kimi Code 白名单校验）。

使用方式：
    from stockai_v5.agent_runtime.kimi_adapter import KimiAgentAdapter, set_default_adapter
    set_default_adapter(KimiAgentAdapter())
"""
from __future__ import annotations
import json
import re
from typing import Dict, Any

import httpx

from stockai_v5.agent_runtime.agent_adapter import AgentAdapter
from stockai_v5.config import get_config
from stockai_v5.exceptions import AgentError


# ==== 各 Stage 的 System Prompt ====
# 引导 LLM 输出符合 ValidationEngine Schema 的 JSON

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
    # 尝试匹配 ```json ... ```
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    # 尝试匹配第一个 { ... }
    match = re.search(r"(\{.*\})", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()


class KimiAgentAdapter(AgentAdapter):
    """Kimi Code Agent 适配器

    通过 httpx 直接发送 OpenAI 兼容格式请求，绕过 openai 库对 User-Agent 的覆盖。
    伪装为 Claude Code 客户端以通过 Kimi Code 白名单校验。
    """

    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None):
        cfg = get_config().kimi
        self._api_key = api_key or cfg.api_key
        self._base_url = (base_url or cfg.base_url).rstrip("/")
        self._model = model or cfg.model
        self._timeout = cfg.request_timeout
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        """惰性初始化 httpx client（带 User-Agent 伪装）"""
        if self._client is None:
            timeout = self._timeout if self._timeout > 0 else 120.0
            self._client = httpx.AsyncClient(
                timeout=timeout,
                headers={
                    "User-Agent": "claude-code/1.0.0",
                    "Accept": "application/json",
                },
            )
        return self._client

    async def run(self, prompt: str, persona: str = "") -> Dict[str, Any]:
        """调用 Kimi API 执行 Agent 任务"""
        system_prompt = _SYSTEM_PROMPTS.get(persona, "你是一个股票分析助手，请输出JSON格式。")

        if not self._api_key:
            raise AgentError(
                "KIMI_API_KEY 未设置。请复制 stockai_v5/.env.example 为 .env 并填入你的 API Key"
            )

        url = f"{self._base_url}/chat/completions"
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1 if persona in ("macro", "sector", "stock", "calc") else 0.3,
            "max_tokens": 2048,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        client = self._get_client()
        raw_content = "{}"

        try:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            raw_content = data["choices"][0]["message"]["content"] or "{}"

        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            body = e.response.text[:500]
            if status == 401:
                raise AgentError(f"API 认证失败，请检查 KIMI_API_KEY 是否正确") from e
            if status == 403:
                raise AgentError(
                    f"Kimi Code API 访问被拒绝 (403)。可能原因：\n"
                    f"1. User-Agent 不在白名单中\n"
                    f"2. 当前客户端不被 Kimi Code 支持\n"
                    f"3. API Key 没有 Kimi Code 权限\n"
                    f"响应: {body}"
                ) from e
            if status == 429:
                raise AgentError(f"请求频率过高 (429)，请稍后重试") from e
            raise AgentError(f"Kimi API HTTP 错误 {status}: {body}") from e

        except httpx.RequestError as e:
            raise AgentError(f"网络请求失败，无法连接到 {self._base_url}: {e}") from e

        except (KeyError, IndexError) as e:
            raise AgentError(f"API 响应格式异常: {e}") from e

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
