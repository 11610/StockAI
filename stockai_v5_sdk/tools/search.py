"""
搜索工具 —— Web 搜索封装。
"""
from agents import function_tool


@function_tool
def search_web(query: str) -> str:
    """
    搜索实时金融数据。
    返回搜索结果摘要。
    """
    # 实际实现应调用搜索引擎 API
    # 这里返回 Mock 结果用于演示
    return f"[搜索 Mock] 查询: {query}\n结果: 模拟搜索结果"
