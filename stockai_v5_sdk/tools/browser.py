"""
浏览器工具 —— Playwright 页面快照。
"""
from agents import function_tool


@function_tool
def browser_snapshot(url: str) -> str:
    """
    访问页面获取数据。
    返回页面内容摘要。
    """
    # 实际实现应使用 Playwright
    return f"[浏览器 Mock] URL: {url}\n内容: 模拟页面内容"
