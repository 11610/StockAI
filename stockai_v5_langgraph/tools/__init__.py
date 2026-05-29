"""
StockAI v5 - 工具层
MCP Tool Wrapper + 搜索 + 浏览器工具
"""

from .tool_wrapper import ToolWrapper
from .search import search_web
from .browser import browser_snapshot

__all__ = ["ToolWrapper", "search_web", "browser_snapshot"]
