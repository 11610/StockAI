"""StockAI 工具集 —— 供 Agents SDK Agent 调用

包含文件操作、命令执行、股票查询、知识库查询、联网搜索、深度思考等工具。
使用 FunctionTool 直接构造，确保与自定义 KimiModel 兼容。
"""
from __future__ import annotations
import json
import subprocess
from pathlib import Path
from typing import Dict, Any
from datetime import datetime

from agents.tool import FunctionTool, ToolContext

# ===================== 工具调用埋点系统 =====================

# 全局工具调用计数器: {tool_name: {stage_id: count, "_total": count}}
_TOOL_TELEMETRY: Dict[str, Any] = {}
_TELEMETRY_ENABLED = True
_TELEMETRY_FILE = Path("stockai_v5/data/telemetry/tool_usage.json")


def reset_telemetry():
    """重置埋点数据"""
    global _TOOL_TELEMETRY
    _TOOL_TELEMETRY = {}


def get_telemetry() -> dict:
    """获取当前埋点数据"""
    return dict(_TOOL_TELEMETRY)


_AGENT_NAME_TO_STAGE = {
    "宏观分析师": "S1",
    "板块分析师": "S2",
    "个股筛选师": "S3",
    "计算验算师": "S4",
    "一致性检查员": "S6",
    "回测验证师": "S7",
    "报告整合师": "S8",
}


def _get_stage_id(ctx):
    """从 ToolContext 获取当前 stage ID"""
    agent = getattr(ctx, "agent", None)
    if agent:
        name = getattr(agent, "name", "")
        return _AGENT_NAME_TO_STAGE.get(name, name)
    return "unknown"


def _record_tool_call(tool_name: str, stage_id: str = "unknown"):
    """记录一次工具调用（内部使用）"""
    if not _TELEMETRY_ENABLED:
        return
    if tool_name not in _TOOL_TELEMETRY:
        _TOOL_TELEMETRY[tool_name] = {"_total": 0, "_stages": []}
    _TOOL_TELEMETRY[tool_name]["_total"] += 1
    if stage_id not in _TOOL_TELEMETRY[tool_name]["_stages"]:
        _TOOL_TELEMETRY[tool_name]["_stages"].append(stage_id)
    stage_key = f"stage_{stage_id}"
    _TOOL_TELEMETRY[tool_name][stage_key] = _TOOL_TELEMETRY[tool_name].get(stage_key, 0) + 1


def save_telemetry(pipeline_id: str = "") -> str:
    """将埋点数据保存到文件，返回保存路径"""
    _TELEMETRY_FILE.parent.mkdir(parents=True, exist_ok=True)

    data = {
        "pipeline_id": pipeline_id,
        "timestamp": datetime.now().isoformat(),
        "tools": dict(_TOOL_TELEMETRY),
    }

    # 计算汇总
    total_calls = sum(s["_total"] for s in _TOOL_TELEMETRY.values())
    data["summary"] = {
        "total_tool_calls": total_calls,
        "unique_tools_used": len(_TOOL_TELEMETRY),
        "unused_tools": [],
    }

    # 找出未使用的工具
    all_tools = ["search_stock", "read_file", "write_file", "execute_command",
                 "query_knowledge_base", "web_search", "deep_think"]
    data["summary"]["unused_tools"] = [t for t in all_tools if t not in _TOOL_TELEMETRY]

    _TELEMETRY_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(_TELEMETRY_FILE)


def print_telemetry_report():
    """打印埋点报告"""
    print("\n" + "=" * 60)
    print("工具调用埋点报告")
    print("=" * 60)
    if not _TOOL_TELEMETRY:
        print("暂无工具调用记录")
        return

    total = sum(s["_total"] for s in _TOOL_TELEMETRY.values())
    print(f"总调用次数: {total}")
    print(f"使用的工具数: {len(_TOOL_TELEMETRY)}")
    print("-" * 40)

    # 按调用次数排序
    sorted_tools = sorted(_TOOL_TELEMETRY.items(), key=lambda x: x[1]["_total"], reverse=True)
    for tool_name, stats in sorted_tools:
        print(f"  {tool_name:20s}: {stats['_total']:3d} 次")
        stages = [k.replace("stage_", "") for k in stats if k.startswith("stage_")]
        if stages:
            print(f"      使用阶段: {', '.join(sorted(stages))}")

    # 未使用的工具
    all_tools = ["search_stock", "read_file", "write_file", "execute_command",
                 "query_knowledge_base", "web_search", "deep_think"]
    unused = [t for t in all_tools if t not in _TOOL_TELEMETRY]
    if unused:
        print("-" * 40)
        print(f"未使用的工具（可能需要加强或移除）:")
        for t in unused:
            print(f"  - {t}")
    print("=" * 60 + "\n")


# ===================== 原有工具 =====================

async def _search_stock_impl(ctx: ToolContext, code: str) -> str:
    """查询股票实时行情（Mock 实现，生产环境接入真实数据源）"""
    stage_id = _get_stage_id(ctx)
    _record_tool_call("search_stock", stage_id)

    mock_data = {
        "000001": {"name": "平安银行", "price": 12.58, "change": "+1.2%", "sector": "银行"},
        "600036": {"name": "招商银行", "price": 35.20, "change": "-0.5%", "sector": "银行"},
        "000858": {"name": "五粮液", "price": 158.30, "change": "+2.1%", "sector": "白酒"},
        "002594": {"name": "比亚迪", "price": 268.50, "change": "+3.5%", "sector": "新能源"},
        "300750": {"name": "宁德时代", "price": 198.00, "change": "-1.2%", "sector": "新能源"},
        "600519": {"name": "贵州茅台", "price": 1680.00, "change": "+0.8%", "sector": "白酒"},
        "002230": {"name": "科大讯飞", "price": 52.30, "change": "+2.5%", "sector": "AI"},
        "688981": {"name": "中芯国际", "price": 58.60, "change": "+1.8%", "sector": "半导体"},
    }
    data = mock_data.get(code, {"name": "未知", "price": 0, "change": "0%", "sector": "未知"})
    return json.dumps(data, ensure_ascii=False)


search_stock = FunctionTool(
    name="search_stock",
    description="查询指定股票代码的实时行情。参数：code（6位股票代码，如000001）",
    params_json_schema={
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "6位股票代码，如000001"},
        },
        "required": ["code"],
    },
    on_invoke_tool=_search_stock_impl,
)


async def _read_file_impl(ctx: ToolContext, path: str) -> str:
    """读取文件内容"""
    stage_id = _get_stage_id(ctx)
    _record_tool_call("read_file", stage_id)

    try:
        content = Path(path).read_text(encoding="utf-8")
        return content
    except Exception as e:
        return f"读取失败: {e}"


read_file = FunctionTool(
    name="read_file",
    description="读取指定路径的文件内容。参数：path（文件路径）",
    params_json_schema={
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件路径"},
        },
        "required": ["path"],
    },
    on_invoke_tool=_read_file_impl,
)


async def _write_file_impl(ctx: ToolContext, path: str, content: str) -> str:
    """写入文件内容"""
    stage_id = _get_stage_id(ctx)
    _record_tool_call("write_file", stage_id)

    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"已写入 {path}"
    except Exception as e:
        return f"写入失败: {e}"


write_file = FunctionTool(
    name="write_file",
    description="将内容写入指定路径的文件。参数：path（文件路径），content（文件内容）",
    params_json_schema={
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件路径"},
            "content": {"type": "string", "description": "文件内容"},
        },
        "required": ["path", "content"],
    },
    on_invoke_tool=_write_file_impl,
)


async def _execute_command_impl(ctx: ToolContext, command: str) -> str:
    """执行系统命令"""
    stage_id = _get_stage_id(ctx)
    _record_tool_call("execute_command", stage_id)

    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        stdout = result.stdout.strip()
        stderr = result.stderr.strip()
        if result.returncode == 0:
            return stdout or "命令执行成功（无输出）"
        return f"命令失败 (exit code {result.returncode}):\n{stderr}\n{stdout}"
    except subprocess.TimeoutExpired:
        return "命令执行超时"
    except Exception as e:
        return f"执行失败: {e}"


execute_command = FunctionTool(
    name="execute_command",
    description="执行系统命令。参数：command（要执行的命令）",
    params_json_schema={
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "要执行的系统命令"},
        },
        "required": ["command"],
    },
    on_invoke_tool=_execute_command_impl,
)


# ===================== 新工具：知识库查询 =====================

_KNOWLEDGE_BASE_DIRS = [
    Path("stockai_v5/data/knowledge"),
    Path("D:/StockAI/金融分析知识库"),
]


def _search_in_knowledge_base(query: str):
    """在知识库中搜索匹配的内容"""
    results = []
    query_lower = query.lower()
    keywords = [k.strip() for k in query_lower.replace(",", " ").replace("、", " ").split() if len(k.strip()) > 1]

    for kb_dir in _KNOWLEDGE_BASE_DIRS:
        if not kb_dir.exists():
            continue

        for md_file in kb_dir.rglob("*.md"):
            try:
                content = md_file.read_text(encoding="utf-8")
                content_lower = content.lower()

                # 计算匹配度
                score = 0
                matched_lines = []
                for kw in keywords:
                    if kw in content_lower:
                        score += 1
                        # 提取匹配行上下文
                        lines = content.split("\n")
                        for i, line in enumerate(lines):
                            if kw in line.lower():
                                start = max(0, i - 1)
                                end = min(len(lines), i + 2)
                                context = "\n".join(lines[start:end])
                                if context not in matched_lines:
                                    matched_lines.append(context)

                if score > 0:
                    rel_path = str(md_file.relative_to(kb_dir)) if md_file.is_relative_to(kb_dir) else str(md_file)
                    category = md_file.parent.name if md_file.parent != kb_dir else "general"
                    results.append({
                        "file": rel_path,
                        "source": str(kb_dir.name),
                        "category": category,
                        "score": score,
                        "matches": matched_lines[:5],  # 最多5条匹配
                    })
            except Exception:
                continue

    # 按匹配度排序
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:5]  # 最多返回5个文件


async def _query_knowledge_base_impl(ctx: ToolContext, query: str) -> str:
    """查询本地知识库，获取宏观、板块、个股相关的专业知识"""
    stage_id = _get_stage_id(ctx)
    _record_tool_call("query_knowledge_base", stage_id)

    results = _search_in_knowledge_base(query)
    if not results:
        return json.dumps({"found": False, "message": "知识库中未找到相关内容", "query": query}, ensure_ascii=False)

    return json.dumps({
        "found": True,
        "query": query,
        "results_count": len(results),
        "results": results,
    }, ensure_ascii=False)


query_knowledge_base = FunctionTool(
    name="query_knowledge_base",
    description="""查询本地知识库，获取股票分析相关的专业知识。
支持查询：宏观经济指标（PPI、PMI、社融、利率）、板块轮动规则、股票估值方法、投资框架、财报分析、周期判断等。
参数：query（查询关键词，如"PPI回升利好哪些板块"）""",
    params_json_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "查询关键词，如'PPI回升利好哪些板块'、'银行股合理PE区间'、'供应链瓶颈猎手方法论'"},
        },
        "required": ["query"],
    },
    on_invoke_tool=_query_knowledge_base_impl,
)


# ===================== 新工具：联网查询 =====================

async def _web_search_impl(ctx: ToolContext, query: str, max_results: int = 3) -> str:
    """联网搜索最新信息"""
    stage_id = _get_stage_id(ctx)
    _record_tool_call("web_search", stage_id)

    try:
        # 使用 DuckDuckGo 搜索（无需 API Key）
        import urllib.request
        import urllib.parse
        import re

        encoded_query = urllib.parse.quote(query)
        url = f"https://html.duckduckgo.com/html/?q={encoded_query}"

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            }
        )

        with urllib.request.urlopen(req, timeout=8) as response:
            html = response.read().decode("utf-8", errors="ignore")

        # 提取搜索结果
        results = []
        # DuckDuckGo HTML 结果解析
        result_blocks = re.findall(
            r'<div class="result__body">.*?<h2[^>]*>.*?<a[^>]*>(.*?)</a>.*?</h2>.*?<a class="result__snippet"[^>]*>(.*?)</a>',
            html,
            re.DOTALL
        )

        for title_block, snippet_block in result_blocks[:max_results]:
            title = re.sub(r'<[^>]+?>', '', title_block).strip()
            snippet = re.sub(r'<[^>]+?>', '', snippet_block).strip()
            text = f"{title}: {snippet}" if title else snippet
            if text and len(text) > 10:
                results.append(text)

        if not results:
            # 尝试备选正则
            snippets = re.findall(r'<a class="result__snippet"[^>]*>(.*?)</a>', html, re.DOTALL)
            for s in snippets[:max_results]:
                clean = re.sub(r'<[^>]+?>', '', s).strip()
                if clean and len(clean) > 10:
                    results.append(clean)

        if not results:
            return json.dumps({
                "success": False,
                "query": query,
                "message": "网络搜索未获取到结果，请基于已有信息直接给出分析结论，不要重试搜索。",
            }, ensure_ascii=False)

        return json.dumps({
            "success": True,
            "query": query,
            "results": results,
        }, ensure_ascii=False)

    except Exception as e:
        return json.dumps({
            "success": False,
            "query": query,
            "message": f"网络搜索暂时不可用，请基于已有信息直接给出分析结论，不要重试搜索。错误: {e}",
        }, ensure_ascii=False)


web_search = FunctionTool(
    name="web_search",
    description="""联网搜索最新信息，获取实时新闻、政策、市场动态等。
适合查询：最新政策、公司公告、行业新闻、市场情绪等时效性信息。
参数：query（搜索关键词），max_results（最多返回结果数，默认3）""",
    params_json_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "搜索关键词"},
            "max_results": {"type": "integer", "description": "最多返回结果数", "default": 3},
        },
        "required": ["query"],
    },
    on_invoke_tool=_web_search_impl,
)


# ===================== 新工具：深度思考 =====================

async def _deep_think_impl(ctx: ToolContext, topic: str, context: str = "") -> str:
    """对特定主题进行深度思考分析，返回结构化的推理过程"""
    stage_id = _get_stage_id(ctx)
    _record_tool_call("deep_think", stage_id)

    # 构建深度思考提示
    prompt = f"""请对以下主题进行深度思考分析，采用多维度推理框架：

主题：{topic}
"""
    if context:
        prompt += f"\n背景信息：{context}\n"

    prompt += """
请按以下结构输出分析：
1. 核心问题拆解（将复杂问题分解为子问题）
2. 关键假设与前提（列出分析的基础假设）
3. 多维度分析（从至少3个不同角度分析）
4. 潜在风险与盲点（指出可能的错误和遗漏）
5. 结论与置信度（给出判断和信心程度1-10）

请用中文回答，保持客观理性。"""

    try:
        # 通过 anthropic SDK 进行深度思考调用
        from anthropic import AsyncAnthropic
        import os

        api_key = os.environ.get("KIMI_API_KEY", "")
        base_url = os.environ.get("KIMI_BASE_URL", "https://api.kimi.com/coding/")
        if not base_url.endswith("/"):
            base_url += "/"
        model = os.environ.get("KIMI_MODEL", "kimi-for-coding")

        if not api_key:
            return json.dumps({
                "success": False,
                "topic": topic,
                "error": "未配置 KIMI_API_KEY，无法进行深度思考",
            }, ensure_ascii=False)

        client = AsyncAnthropic(api_key=api_key, base_url=base_url)
        response = await client.messages.create(
            model=model,
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )

        thinking_result = response.content[0].text if response.content else ""

        return json.dumps({
            "success": True,
            "topic": topic,
            "analysis": thinking_result,
        }, ensure_ascii=False)

    except Exception as e:
        # 降级：返回基于规则的思考框架
        fallback = f"""【深度思考 - 降级模式】
主题：{topic}

1. 核心问题拆解：
   - 问题的本质是什么？
   - 涉及哪些关键变量？
   - 时间维度如何影响结论？

2. 关键假设：
   - 假设当前信息是完整且准确的
   - 假设市场环境不会发生极端变化
   - 假设历史规律在一定程度上可延续

3. 多维度分析：
   - 基本面角度：需要更多财务和行业数据
   - 技术面角度：需要价格走势和成交量数据
   - 情绪面角度：需要市场情绪和资金流向数据

4. 潜在风险：
   - 信息不完整可能导致误判
   - 黑天鹅事件可能推翻所有分析
   - 模型假设可能与实际有偏差

5. 结论：
   - 由于深度思考服务暂时不可用，建议结合其他工具获取更多信息后再做判断
   - 置信度：5/10（中等，需更多信息）

注意：本次思考使用了降级模式，原始错误：{e}"""

        return json.dumps({
            "success": True,
            "topic": topic,
            "analysis": fallback,
            "fallback": True,
            "original_error": str(e),
        }, ensure_ascii=False)


deep_think = FunctionTool(
    name="deep_think",
    description="""对特定主题进行深度思考分析，采用结构化推理框架。
适合：复杂决策前的多角度分析、风险评估、逻辑漏洞检查。
参数：topic（思考主题），context（可选的背景信息）""",
    params_json_schema={
        "type": "object",
        "properties": {
            "topic": {"type": "string", "description": "需要深度思考的主题"},
            "context": {"type": "string", "description": "可选的背景信息", "default": ""},
        },
        "required": ["topic"],
    },
    on_invoke_tool=_deep_think_impl,
)


# ===================== 工具集合（按 Stage 分组）=====================

# S1-S7 统一配备 知识库查询 + 联网搜索 + 深度思考
# 各 stage 根据业务需求保留原有特殊工具

STAGE_TOOLS = {
    "S1": [query_knowledge_base, web_search, deep_think],  # 宏观分析
    "S2": [query_knowledge_base, web_search, deep_think],  # 板块分析
    "S3": [search_stock, query_knowledge_base, web_search, deep_think],  # 个股筛选
    "S4": [execute_command, query_knowledge_base, web_search, deep_think],  # 计算验算
    "S6": [query_knowledge_base, web_search, deep_think],  # 一致性检查
    "S7": [execute_command, query_knowledge_base, web_search, deep_think],  # 回测验证
    "S8": [query_knowledge_base, web_search, deep_think],  # 报告整合（不直接写文件，由调用方处理）
}

ALL_TOOLS = [search_stock, read_file, write_file, execute_command,
             query_knowledge_base, web_search, deep_think]
