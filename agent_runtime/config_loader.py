"""统一配置中心加载器。

从 `.kimi/config/thresholds.json` 读取所有阈值、权重和约束，
供代码层（schemas.py、service.py 等）统一引用，避免硬编码分散在多处。

使用方式：
    from agent_runtime.config_loader import THRESHOLDS
    pe_max = THRESHOLDS["fundamental"]["pe"]["max"]
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


_CONFIG_PATH = Path(".kimi/config/thresholds.json")


def _load_thresholds(path: Path = _CONFIG_PATH) -> Dict[str, Any]:
    """加载阈值配置文件。"""
    if not path.exists():
        raise FileNotFoundError(f"阈值配置文件不存在: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


# 模块级缓存，首次导入时加载
THRESHOLDS: Dict[str, Any] = _load_thresholds()


def get_threshold(*keys: str) -> Any:
    """按层级键读取阈值。

    示例：
        get_threshold("fundamental", "pe", "max")  # 返回 60
        get_threshold("technical", "signal_thresholds", "buy")  # 返回 65
    """
    value: Any = THRESHOLDS
    for key in keys:
        if not isinstance(value, dict):
            raise KeyError(f"无法在 {value} 中继续查找键 {key}")
        value = value[key]
    return value


def reload_thresholds() -> None:
    """运行时重新加载阈值配置（用于热更新）。"""
    global THRESHOLDS
    THRESHOLDS = _load_thresholds()
