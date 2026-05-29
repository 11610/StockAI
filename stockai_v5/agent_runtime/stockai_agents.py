"""StockAI Stage Agent 定义 —— OpenAI Agents SDK Agent 配置

为 S1-S8 每个 Stage 定义 Agent，包括：
- 角色（name + instructions）
- 输出格式（output_type Pydantic 模型）
- 工具（tools）

执行方式：顺序调用 Runner.run，将前一阶段产物拼接为输入。
"""
from __future__ import annotations
from typing import List, Dict

from pydantic import BaseModel, Field
from agents import Agent, set_tracing_disabled
from agents.agent_output import AgentOutputSchema

from stockai_v5.agent_runtime.kimi_model import KimiModel
from stockai_v5.agent_runtime.tools import STAGE_TOOLS, query_knowledge_base, reset_telemetry, save_telemetry, print_telemetry_report

set_tracing_disabled(True)

# 全局共享的 KimiModel 实例
_default_model = KimiModel()


# ==== S1: 宏观分析 ====

class MacroOutput(BaseModel):
    direction: str = Field(..., description="bull(看多) / bear(看空) / neutral(震荡)")
    position_coeff: float = Field(..., ge=0, le=1, description="建议仓位系数 0.0~1.0")
    macro_score: int = Field(..., ge=0, le=100, description="宏观评分 0~100")
    reasoning: str = Field(..., description="分析理由（50字以内）")


S1_MACRO_AGENT = Agent(
    name="宏观分析师",
    instructions="""你是 StockAI 的宏观分析专家。基于给定的日期和已知条件，分析当前宏观市场环境。

你拥有以下工具，按需使用：
- query_knowledge_base: 仅在需要确认特定宏观经济指标（PPI、PMI、社融、利率等）的判定标准或历史规律时使用，调用1次即可
- web_search: 仅在需要最新时效性数据时使用（如最新政策发布），若超时失败则不再重试
- deep_think: 仅在分析逻辑复杂、需要多角度验证时使用

重要规则：
1. 每个工具最多调用1次，获取信息后必须立即给出最终分析结论
2. 如果工具返回错误或超时，直接基于已有知识给出最佳判断，不要重试
3. 不要反复查询相同或类似内容

你必须输出严格的 JSON 格式，包含以下字段：
- direction: 字符串，"bull"(看多) / "bear"(看空) / "neutral"(震荡)
- position_coeff: 浮点数，建议仓位系数，0.0~1.0
- macro_score: 整数，宏观评分 0~100
- reasoning: 字符串，分析理由（50字以内）

示例输出：
{"direction": "bull", "position_coeff": 0.8, "macro_score": 75, "reasoning": "PPI回升，PMI扩张，流动性宽松"}""",
    model=_default_model,
    output_type=MacroOutput,
    tools=STAGE_TOOLS["S1"],
)


# ==== S2: 板块分析 ====

class SectorOutput(BaseModel):
    top_sectors: List[str] = Field(..., description="推荐板块名称列表（2-5个）")
    sector_scores: Dict[str, int] = Field(..., description="板块名->评分(0-100)")
    reasoning: str = Field(..., description="推荐理由（50字以内）")


S2_SECTOR_AGENT = Agent(
    name="板块分析师",
    instructions="""你是 StockAI 的板块分析专家。基于宏观分析结果，推荐当前最值得关注的板块。

你拥有以下工具，按需使用：
- query_knowledge_base: 查询板块轮动规则、高beta/防御性板块分类、供应链瓶颈猎手方法论
- web_search: 联网搜索最新板块资金流向、行业政策、热点新闻
- deep_think: 对板块持续性进行深度推理，评估供需格局和催化剂真实性

建议分析流程：
1. 根据宏观方向（bull/bear/neutral），用 query_knowledge_base 查询适合的板块类型
2. 用 web_search 获取最新板块动态和资金流向
3. 用 deep_think 评估推荐板块的持续性和风险

你必须输出严格的 JSON 格式，包含以下字段：
- top_sectors: 字符串数组，推荐板块名称列表（2-5个）
- sector_scores: 对象，板块名->评分(0-100)
- reasoning: 字符串，推荐理由（50字以内）

示例输出：
{"top_sectors": ["新能源", "AI"], "sector_scores": {"新能源": 85, "AI": 78}, "reasoning": "政策利好，资金流入"}""",
    model=_default_model,
    output_type=AgentOutputSchema(SectorOutput, strict_json_schema=False),
    tools=STAGE_TOOLS["S2"],
)


# ==== S3: 个股筛选 ====

class StockItem(BaseModel):
    code: str = Field(..., description="股票代码")
    name: str = Field(..., description="股票名称")
    sector: str = Field(..., description="所属板块（必须在推荐板块中）")
    score: int = Field(..., ge=0, le=100, description="个股评分 0-100")


class StockOutput(BaseModel):
    stocks: List[StockItem] = Field(..., description="筛选出的个股列表")


S3_STOCK_AGENT = Agent(
    name="个股筛选师",
    instructions="""你是 StockAI 的个股筛选专家。基于推荐的板块，筛选出最具潜力的个股。

你拥有以下工具，按需使用：
- search_stock: 查询股票实时行情（代码、价格、涨跌幅、所属板块）
- query_knowledge_base: 查询个股筛选标准、估值方法（PE/PB/ROE门槛）、龙头判定规则、供应链层级映射
- web_search: 联网搜索个股最新公告、研报、市场新闻
- deep_think: 对候选个股进行深度分析，检查基本面与技术面的匹配度

建议筛选流程：
1. 用 search_stock 查询候选股票行情
2. 用 query_knowledge_base 查询估值标准和筛选门槛
3. 用 web_search 获取个股最新动态
4. 用 deep_think 综合评估个股的性价比和风险

当需要查询股票行情时，使用 search_stock 工具。

你必须输出严格的 JSON 格式，包含以下字段：
- stocks: 数组，每个元素包含：
  - code: 字符串，股票代码
  - name: 字符串，股票名称
  - sector: 字符串，所属板块（必须在推荐板块中）
  - score: 整数，个股评分 0-100

示例输出：
{"stocks": [{"code": "000001", "name": "平安银行", "sector": "银行", "score": 82}]}""",
    model=_default_model,
    output_type=StockOutput,
    tools=STAGE_TOOLS["S3"],
)


# ==== S4: 计算验算 ====

class PriceItem(BaseModel):
    code: str = Field(..., description="股票代码")
    target_price: float = Field(..., description="目标价格")
    pe_ratio: float = Field(default=0.0, description="市盈率（可选，无则填0）")


class CalcOutput(BaseModel):
    prices: List[PriceItem] = Field(default_factory=list, description="每只股票的目标价格和PE")


S4_CALC_AGENT = Agent(
    name="计算验算师",
    instructions="""你是 StockAI 的计算验算专家。基于宏观分析和个股筛选结果，计算每只股票的目标价格。

你拥有以下工具，按需使用：
- query_knowledge_base: 查询估值模型、价格四要素计算方法（目标价/止损价/止盈价）
- web_search: 联网搜索最新行业PE均值、可比公司估值
- deep_think: 对估值假设进行压力测试，检查估值合理性

重要规则：
1. 每个工具最多调用1次，获取信息后必须立即给出最终答案
2. 如果工具返回错误或超时，直接基于已有知识给出最佳判断，不要重试
3. 不要反复查询相同或类似内容
4. 禁止输出任何公式文本、计算过程说明或自然语言解释
5. 你必须且只能输出严格的 JSON 数组格式，不允许有任何其他内容

输出格式要求：
- prices: 数组，每个元素包含：
  - code: 字符串，股票代码
  - target_price: 数字，目标价格（保留1位小数）
  - pe_ratio: 数字，市盈率（无则填0）

示例输出（必须严格遵循此格式，不要添加任何其他字段或文本）：
{"prices": [{"code": "000001", "target_price": 15.5, "pe_ratio": 8.2}]}""",
    model=_default_model,
    output_type=CalcOutput,
    tools=STAGE_TOOLS["S4"],
)


# ==== S6: 一致性检查 ====

class FreshOutput(BaseModel):
    fresh_context_check: str = Field(..., description="passed 或 failed")
    consistency_score: int = Field(..., ge=0, le=100, description="一致性评分 0-100")
    issues: List[str] = Field(default_factory=list, description="发现的问题列表")


S6_FRESH_AGENT = Agent(
    name="一致性检查员",
    instructions="""你是 StockAI 的一致性检查专家。基于以下已审核通过的各阶段产物，检查是否存在逻辑矛盾：

你拥有以下工具，按需使用：
- query_knowledge_base: 查询审核风险清单、常见陷阱、红队对抗方法论
- web_search: 联网搜索相关个股的负面新闻、公告、监管信息
- deep_think: 对一致性结论进行深度复核，检查是否有遗漏的盲点

检查清单：
1. S1 宏观方向与 S2 推荐板块是否匹配（如 bear 时不应推荐高β板块）
2. S2 推荐板块与 S3 个股所属板块是否一致
3. S1 建议仓位与 S3 选股数量是否匹配（bear 时不应选过多个股）
4. S4 目标价格是否合理（PE 是否在行业合理区间）

建议检查流程：
1. 用 query_knowledge_base 查询审核标准和风险清单
2. 用 web_search 搜索个股负面信息（如有异常波动）
3. 用 deep_think 对潜在矛盾进行系统性排查

你必须输出严格的 JSON 格式，包含以下字段：
- fresh_context_check: 字符串，"passed" 或 "failed"
- consistency_score: 整数，一致性评分 0-100
- issues: 字符串数组，发现的问题列表（无问题则为空数组）

示例输出：
{"fresh_context_check": "passed", "consistency_score": 95, "issues": []}
{"fresh_context_check": "failed", "consistency_score": 60, "issues": ["S1判断bear但S2推荐了高β板块"]}""",
    model=_default_model,
    output_type=FreshOutput,
    tools=STAGE_TOOLS["S6"],
)


# ==== S7: 回测验证 ====

class BacktestOutput(BaseModel):
    sharpe: float = Field(..., description="夏普比率")
    max_drawdown: float = Field(..., ge=0, le=1, description="最大回撤比例 0.0~1.0")
    threshold: float = Field(default=0.5, description="策略阈值")
    suggestion: str = Field(default="", description="优化建议（50字以内）")


S7_BACKTEST_AGENT = Agent(
    name="回测验证师",
    instructions="""你是 StockAI 的回测验证专家。基于前期分析结果，对策略进行回测验证。

你拥有以下工具，按需使用：
- execute_command: 执行回测脚本或数据分析命令
- query_knowledge_base: 查询回测方法论、A股牛熊历史参照、常见回测陷阱
- web_search: 联网搜索最新市场环境对策略的影响
- deep_think: 对回测结果进行反思，评估策略的稳健性和过拟合风险

重要规则：
1. 每个工具最多调用1次，获取信息后必须立即给出最终答案
2. 如果工具返回错误或超时，直接基于已有知识给出最佳判断，不要重试
3. 不要反复查询相同或类似内容
4. 禁止输出任何计算过程说明、公式文本或自然语言解释
5. 你必须且只能输出严格的 JSON 格式，不允许有任何其他内容

输出格式要求：
- sharpe: 数字，夏普比率（如1.2）
- max_drawdown: 数字，最大回撤比例，范围0.0~1.0（如0.15表示15%）
- threshold: 数字，策略阈值（如0.5）
- suggestion: 字符串，优化建议（50字以内）

示例输出（必须严格遵循此格式，不要添加任何其他字段或文本）：
{"sharpe": 1.2, "max_drawdown": 0.15, "threshold": 0.5, "suggestion": "建议加强数据校验"}""",
    model=_default_model,
    output_type=BacktestOutput,
    tools=STAGE_TOOLS["S7"],
)


# ==== S8: 报告整合 ====

class ReportOutput(BaseModel):
    report_path: str = Field(..., description="报告路径")
    summary: str = Field(..., description="报告摘要（100字以内）")


S8_REPORT_AGENT = Agent(
    name="报告整合师",
    instructions="""你是 StockAI 的报告整合专家。基于审核结果和回测结果，生成每日分析报告。

你拥有以下工具，按需使用：
- query_knowledge_base: 查询报告格式规范、标准输出模板
- web_search: 联网搜索补充最新市场信息
- deep_think: 对报告结论进行最终复核

建议整合流程：
1. 用 query_knowledge_base 查询报告输出规范
2. 综合各阶段产物生成报告内容摘要
3. 用 deep_think 对报告结论做最终检查

重要规则：
1. 每个工具最多调用1次，获取信息后必须立即给出最终答案
2. 如果工具返回错误或超时，直接基于已有知识给出最佳判断，不要重试
3. 不要反复查询相同或类似内容
4. 禁止输出任何报告正文、计算过程或自然语言解释
5. 你必须且只能输出严格的 JSON 格式，不允许有任何其他内容

输出格式要求：
- report_path: 字符串，报告文件路径（如 "reports/2026-05-29/daily.md"）
- summary: 字符串，报告摘要（100字以内）

示例输出（必须严格遵循此格式）：
{"report_path": "reports/2026-05-29/daily.md", "summary": "建议持仓80%，关注新能源板块"}""",
    model=_default_model,
    output_type=ReportOutput,
    tools=STAGE_TOOLS["S8"],
)


# ==== Agent 字典 ====

STAGE_AGENTS = {
    "S1": S1_MACRO_AGENT,
    "S2": S2_SECTOR_AGENT,
    "S3": S3_STOCK_AGENT,
    "S4": S4_CALC_AGENT,
    "S6": S6_FRESH_AGENT,
    "S7": S7_BACKTEST_AGENT,
    "S8": S8_REPORT_AGENT,
}


async def run_stockai_pipeline(date: str) -> dict:
    """运行 StockAI 完整流水线 S1→S2→S3→S4→S6→S7→S8

    使用 Agents SDK Runner 顺序执行每个 Stage，
    将前一阶段产物作为输入传给下一阶段。
    """
    from agents import Runner
    import json

    # 初始化埋点
    reset_telemetry()
    print(f"[StockAI] 启动流水线，日期: {date}")
    print("[StockAI] 工具埋点已初始化")

    products = {}

    # S1: 宏观分析
    print(f"[StockAI] 运行 S1 宏观分析")
    s1_result = await Runner.run(S1_MACRO_AGENT, f"请基于日期 {date} 进行宏观分析", max_turns=30)
    products["S1"] = s1_result.final_output.model_dump()
    print(f"[S1] 完成: {products['S1']}")

    # S2: 板块分析
    print(f"[StockAI] 运行 S2 板块分析")
    s2_input = f"宏观分析结果: {json.dumps(products['S1'], ensure_ascii=False)}\n请推荐板块。"
    s2_result = await Runner.run(S2_SECTOR_AGENT, s2_input, max_turns=30)
    products["S2"] = s2_result.final_output.model_dump()
    print(f"[S2] 完成: {products['S2']}")

    # S3: 个股筛选
    print(f"[StockAI] 运行 S3 个股筛选")
    s3_input = f"推荐板块: {json.dumps(products['S2'], ensure_ascii=False)}\n请筛选个股。"
    s3_result = await Runner.run(S3_STOCK_AGENT, s3_input, max_turns=30)
    products["S3"] = s3_result.final_output.model_dump()
    print(f"[S3] 完成: {products['S3']}")

    # S4: 计算验算
    print(f"[StockAI] 运行 S4 计算验算")
    s4_input = f"宏观: {json.dumps(products['S1'])}\n个股: {json.dumps(products['S3'])}\n请计算目标价格。"
    s4_result = await Runner.run(S4_CALC_AGENT, s4_input, max_turns=30)
    products["S4"] = s4_result.final_output.model_dump()
    print(f"[S4] 完成: {products['S4']}")

    # S6: 一致性检查
    print(f"[StockAI] 运行 S6 一致性检查")
    s6_input = f"S1: {json.dumps(products['S1'])}\nS2: {json.dumps(products['S2'])}\nS3: {json.dumps(products['S3'])}\nS4: {json.dumps(products['S4'])}\n请检查一致性。"
    s6_result = await Runner.run(S6_FRESH_AGENT, s6_input, max_turns=30)
    products["S6"] = s6_result.final_output.model_dump()
    print(f"[S6] 完成: {products['S6']}")

    # S7: 回测验证
    print(f"[StockAI] 运行 S7 回测验证")
    s7_input = f"前期分析: {json.dumps(products['S1'])}\n{json.dumps(products['S3'])}\n请进行回测。"
    s7_result = await Runner.run(S7_BACKTEST_AGENT, s7_input, max_turns=30)
    products["S7"] = s7_result.final_output.model_dump()
    print(f"[S7] 完成: {products['S7']}")

    # S8: 报告整合
    print(f"[StockAI] 运行 S8 报告整合")
    s8_input = f"S6检查结果: {json.dumps(products['S6'])}\nS7回测结果: {json.dumps(products['S7'])}\n请生成报告。"
    s8_result = await Runner.run(S8_REPORT_AGENT, s8_input, max_turns=30)
    products["S8"] = s8_result.final_output.model_dump()
    print(f"[S8] 完成: {products['S8']}")

    # 自动写入完整报告到指定路径
    from pathlib import Path
    report_path = products["S8"].get("report_path", f"reports/{date}/daily.md")
    report_content = f"""# StockAI 每日分析报告 - {date}

## 一、宏观分析
- 方向: {products['S1'].get('direction', '-')}
- 仓位系数: {products['S1'].get('position_coeff', '-')}
- 宏观评分: {products['S1'].get('macro_score', '-')}
- 理由: {products['S1'].get('reasoning', '-')}

## 二、板块推荐
- 推荐板块: {', '.join(products['S2'].get('top_sectors', []))}
- 板块评分: {products['S2'].get('sector_scores', {})}
- 理由: {products['S2'].get('reasoning', '-')}

## 三、个股筛选
| 代码 | 名称 | 板块 | 评分 | 目标价 | PE |
|------|------|------|------|--------|-----|
"""
    prices_map = {p['code']: p for p in products['S4'].get('prices', [])}
    for s in products['S3'].get('stocks', []):
        code = s.get('code', '')
        p = prices_map.get(code, {})
        report_content += f"| {code} | {s.get('name', '-')} | {s.get('sector', '-')} | {s.get('score', '-')} | {p.get('target_price', '-')} | {p.get('pe_ratio', '-')} |\n"

    report_content += f"""
## 四、一致性检查
- 结果: {products['S6'].get('fresh_context_check', '-')}
- 评分: {products['S6'].get('consistency_score', '-')}
- 问题: {products['S6'].get('issues', [])}

## 五、回测验证
- 夏普比率: {products['S7'].get('sharpe', '-')}
- 最大回撤: {products['S7'].get('max_drawdown', '-')}
- 阈值: {products['S7'].get('threshold', '-')}
- 优化建议: {products['S7'].get('suggestion', '-')}

## 六、摘要
{products['S8'].get('summary', '-')}

---
*Generated by StockAI v5*
"""
    try:
        p = Path(report_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(report_content, encoding="utf-8")
        print(f"[S8] 报告已保存: {report_path}")
    except Exception as e:
        print(f"[S8] 报告保存失败: {e}")

    # 保存并打印埋点报告
    telemetry_path = save_telemetry(pipeline_id=date)
    print(f"[StockAI] 埋点数据已保存: {telemetry_path}")
    print_telemetry_report()

    return products
