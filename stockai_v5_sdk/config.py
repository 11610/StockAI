"""StockAI v5.1 配置管理"""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from typing import Dict, Any
from dotenv import load_dotenv

load_dotenv()


@dataclass
class LLMConfig:
    """LLM 配置 —— 默认使用 Kimi Code"""
    api_key: str = field(default_factory=lambda: os.getenv("KIMI_API_KEY", os.getenv("OPENAI_API_KEY", "")))
    base_url: str = field(default_factory=lambda: os.getenv("KIMI_BASE_URL", "https://api.kimi.com/coding/v1"))
    model: str = field(default_factory=lambda: os.getenv("KIMI_MODEL", os.getenv("DEFAULT_MODEL", "kimi-for-coding")))
    audit_model: str = field(default_factory=lambda: os.getenv("AUDIT_MODEL", "claude-opus-4-7"))
    request_timeout: float = field(default_factory=lambda: float(os.getenv("KIMI_REQUEST_TIMEOUT", "0")))


@dataclass
class PipelineConfig:
    max_retries: int = field(default_factory=lambda: int(os.getenv("STOCKAI_PIPELINE_MAX_RETRIES", "3")))
    stage_timeout_seconds: float = field(default_factory=lambda: float(os.getenv("STOCKAI_PIPELINE_STAGE_TIMEOUT", "0")))
    pipeline_timeout_seconds: float = field(default_factory=lambda: float(os.getenv("STOCKAI_PIPELINE_TIMEOUT", "0")))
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
    api_max_concurrent: int = field(default_factory=lambda: int(os.getenv("STOCKAI_API_MAX_CONCURRENT", "10")))
    checkpoint_max_keep: int = field(default_factory=lambda: int(os.getenv("STOCKAI_CHECKPOINT_MAX_KEEP", "100")))
    checkpoint_auto_cleanup: bool = field(default_factory=lambda: os.getenv("STOCKAI_CHECKPOINT_AUTO_CLEANUP", "true").lower() == "true")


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
