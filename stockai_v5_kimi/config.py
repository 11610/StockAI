"""StockAI v5.1 配置管理"""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from typing import Dict, Any
from dotenv import load_dotenv

load_dotenv()


@dataclass
class LLMConfig:
    """LLM 配置 —— 默认使用 Kimi"""
    api_key: str = field(default_factory=lambda: os.getenv("KIMI_API_KEY", ""))
    base_url: str = field(default_factory=lambda: os.getenv("KIMI_BASE_URL", "https://api.moonshot.cn/v1"))
    model: str = field(default_factory=lambda: os.getenv("DEFAULT_MODEL", "kimi-k2-5"))
    audit_model: str = field(default_factory=lambda: os.getenv("AUDIT_MODEL", "kimi-k2-5"))
    request_timeout: float = 120.0


@dataclass
class PipelineConfig:
    max_retries: int = 3
    stage_timeout_seconds: float = 0.0  # 0 表示不限制
    pipeline_timeout_seconds: float = 0.0  # 0 表示不限制
    max_log_entries: int = 5000
    max_concurrent_stocks: int = 3


@dataclass
class AppConfig:
    llm: LLMConfig = field(default_factory=LLMConfig)
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    debug: bool = field(default_factory=lambda: os.getenv("DEBUG", "false").lower() == "true")
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    max_cost_per_run: float = field(default_factory=lambda: float(os.getenv("MAX_COST_PER_RUN", "5.0")))
    data_dir: str = field(default_factory=lambda: os.getenv("DATA_DIR", "data"))
    checkpoint_dir: str = field(default_factory=lambda: os.getenv("CHECKPOINT_DIR", "data/checkpoint"))
    products_dir: str = field(default_factory=lambda: os.getenv("PRODUCTS_DIR", "data/products"))


# 全局配置实例
_config: AppConfig | None = None


def get_config() -> AppConfig:
    """获取全局配置（单例）"""
    global _config
    if _config is None:
        _config = AppConfig()
    return _config


def set_config(config: AppConfig):
    """设置全局配置（测试用）"""
    global _config
    _config = config
