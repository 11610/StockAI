"""
StockAI v5 - External Validation Layer
外部校验引擎：与执行层物理隔离的独立校验体系
"""

from .engine import ValidationEngine

__all__ = ["ValidationEngine"]
