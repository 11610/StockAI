"""
搜索工具
支持 Web 搜索和搜索结果缓存
"""

import os
import json
import hashlib
from pathlib import Path
from typing import Optional

# 缓存目录
CACHE_DIR = Path("data/cache/search")
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _get_cache_key(query: str) -> str:
    """生成缓存 key"""
    return hashlib.md5(query.encode()).hexdigest()


def _get_cached_result(query: str) -> Optional[str]:
    """获取缓存结果"""
    cache_key = _get_cache_key(query)
    cache_file = CACHE_DIR / f"{cache_key}.json"
    if cache_file.exists():
        with open(cache_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data.get("result")
    return None


def _save_cache(query: str, result: str):
    """保存缓存结果"""
    cache_key = _get_cache_key(query)
    cache_file = CACHE_DIR / f"{cache_key}.json"
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump({"query": query, "result": result}, f, ensure_ascii=False)


def search_web(query: str) -> str:
    """
    Web 搜索工具。
    实际项目中接入真实搜索 API（如 SerpAPI、Bing Search 等）。
    """
    # 检查缓存
    cached = _get_cached_result(query)
    if cached:
        return f"[Cached] {cached}"

    # 模拟搜索结果
    mock_results = {
        "贵州茅台 PE": "贵州茅台当前PE约28.5倍，处于历史中等水平。",
        "贵州茅台 PB": "贵州茅台当前PB约8.2倍。",
        "宏观经济 PMI": "5月PMI为50.2，位于荣枯线之上。",
        "default": f"搜索 '{query}' 的结果：未找到具体数据（模拟返回）。",
    }

    result = mock_results.get("default")
    for key, val in mock_results.items():
        if key != "default" and key in query:
            result = val
            break

    # 保存缓存
    _save_cache(query, result)

    return result
