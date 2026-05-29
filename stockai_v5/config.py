"""StockAI v5.1 统一配置管理

集中管理所有可配置参数，替代分散在代码中的硬编码。
支持通过 .env 文件和环境变量覆盖默认配置，命名约定：STOCKAI_{SECTION}_{KEY}
"""
from __future__ import annotations
import os
from dataclasses import dataclass, field, replace
from typing import Dict, Any

# 自动加载 .env 文件（如果存在）
try:
    from dotenv import load_dotenv
    _env_path = os.path.join(os.path.dirname(__file__), ".env")
    load_dotenv(_env_path)
except ImportError:
    pass


@dataclass(frozen=True)
class PipelineConfig:
    """流水线运行时配置"""
    max_retries: int = 3
    checkpoint_base_dir: str = "stockai_v5/data/checkpoint"
    date_format: str = "%Y-%m-%d"
    default_date: str = ""  # 空字符串表示使用当天
    stage_timeout_seconds: float = 0.0  # 单个 Stage 执行超时，0 表示不限制
    pipeline_timeout_seconds: float = 0.0  # 整个流水线总超时，0 表示不限制
    max_log_entries: int = 5000  # 执行日志最大条数，0 表示不限制


@dataclass(frozen=True)
class ValidationConfig:
    """校验层配置"""
    schemas: Dict[str, Dict[str, type]] = field(default_factory=lambda: {
        "S1": {"direction": str, "position_coeff": float},
        "S2": {"top_sectors": list},
        "S3": {"stocks": list},
        "S4": {"target_prices": dict},
        "S7": {"backtest_result": dict},
    })


@dataclass(frozen=True)
class CheckpointConfig:
    """Checkpoint 管理配置"""
    base_dir: str = "stockai_v5/data/checkpoint"
    max_keep: int = 100  # 最多保留多少个 checkpoint，0 表示不限制
    auto_cleanup: bool = True  # 是否自动清理旧 checkpoint


@dataclass(frozen=True)
class AuditorConfig:
    """审核器业务规则配置"""
    high_beta_sectors: list = field(default_factory=lambda: ["新能源", "AI", "半导体", "芯片"])
    max_drawdown_threshold: float = 0.5  # 最大回撤阈值
    bear_aggressive_threshold: float = 0.3  # 熊市时过于激进的参数阈值
    s1_required_fields: list = field(default_factory=lambda: ["direction", "position_coeff", "macro_score"])
    s7_required_fields: list = field(default_factory=lambda: ["backtest_result", "model_params"])


@dataclass(frozen=True)
class APIConfig:
    """API 服务配置"""
    title: str = "StockAI Agent Pipeline v5.1"
    version: str = "1.1.0"
    max_concurrent_jobs: int = 10  # 最大并发后台任务数


@dataclass(frozen=True)
class KimiConfig:
    """kimi / OpenAI 兼容 API 配置"""
    api_key: str = field(default_factory=lambda: os.environ.get("KIMI_API_KEY", ""))
    base_url: str = field(default_factory=lambda: os.environ.get("KIMI_BASE_URL", "https://api.moonshot.cn/v1"))
    model: str = field(default_factory=lambda: os.environ.get("KIMI_MODEL", "moonshot-v1-8k"))
    request_timeout: float = field(default_factory=lambda: float(os.environ.get("KIMI_REQUEST_TIMEOUT", "120")))


@dataclass(frozen=True)
class AppConfig:
    """应用全局配置"""
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    validation: ValidationConfig = field(default_factory=ValidationConfig)
    checkpoint: CheckpointConfig = field(default_factory=CheckpointConfig)
    api: APIConfig = field(default_factory=APIConfig)
    auditor: AuditorConfig = field(default_factory=AuditorConfig)
    kimi: KimiConfig = field(default_factory=KimiConfig)


# 全局默认配置实例（可通过环境变量或配置文件覆盖）
_default_config: AppConfig | None = None


def _apply_env_overrides(cfg: AppConfig) -> AppConfig:
    """从环境变量读取覆盖值"""
    # Pipeline overrides
    pipeline_kw = {}
    if (v := os.environ.get("STOCKAI_PIPELINE_MAX_RETRIES")) is not None:
        pipeline_kw["max_retries"] = int(v)
    if (v := os.environ.get("STOCKAI_PIPELINE_STAGE_TIMEOUT")) is not None:
        pipeline_kw["stage_timeout_seconds"] = float(v)
    if (v := os.environ.get("STOCKAI_PIPELINE_TIMEOUT")) is not None:
        pipeline_kw["pipeline_timeout_seconds"] = float(v)
    if pipeline_kw:
        cfg = replace(cfg, pipeline=replace(cfg.pipeline, **pipeline_kw))

    # Checkpoint overrides
    checkpoint_kw = {}
    if (v := os.environ.get("STOCKAI_CHECKPOINT_MAX_KEEP")) is not None:
        checkpoint_kw["max_keep"] = int(v)
    if (v := os.environ.get("STOCKAI_CHECKPOINT_AUTO_CLEANUP")) is not None:
        checkpoint_kw["auto_cleanup"] = v.lower() in ("1", "true", "yes")
    if checkpoint_kw:
        cfg = replace(cfg, checkpoint=replace(cfg.checkpoint, **checkpoint_kw))

    # API overrides
    api_kw = {}
    if (v := os.environ.get("STOCKAI_API_MAX_CONCURRENT")) is not None:
        api_kw["max_concurrent_jobs"] = int(v)
    if api_kw:
        cfg = replace(cfg, api=replace(cfg.api, **api_kw))

    # Auditor overrides
    auditor_kw = {}
    if (v := os.environ.get("STOCKAI_AUDITOR_MAX_DRAWDOWN")) is not None:
        auditor_kw["max_drawdown_threshold"] = float(v)
    if auditor_kw:
        cfg = replace(cfg, auditor=replace(cfg.auditor, **auditor_kw))

    return cfg


def get_config() -> AppConfig:
    """获取当前全局配置（支持环境变量覆盖）"""
    global _default_config
    if _default_config is None:
        _default_config = _apply_env_overrides(AppConfig())
    return _default_config


def set_config(config: AppConfig) -> None:
    """设置全局配置（主要用于测试）"""
    global _default_config
    _default_config = config
