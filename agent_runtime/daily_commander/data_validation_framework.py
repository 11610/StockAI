"""
数据验证框架 (Data Validation Framework)
=======================================
用于 StockAI 项目的数据质量保障，防止错误数据进入分析流程。

核心原则：
1. 每个数据点必须有来源 (source) 和时间戳 (timestamp)
2. 关键数据必须多源交叉验证 (cross-verification)
3. 数据必须标注置信度 (confidence: verified/single-source/stale/estimated)
4. 异常数据必须触发告警 (anomaly detection)
5. 静默使用旧数据是严格禁止的 (no silent fallback to stale data)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from enum import Enum
from typing import Any, Optional


class ConfidenceLevel(str, Enum):
    """数据置信度分级"""
    VERIFIED = "verified"           # 多源一致，高可信
    SINGLE_SOURCE = "single-source" # 仅单源，中等可信
    STALE = "stale"                 # 数据非当日/非最新，低可信
    ESTIMATED = "estimated"         # 估算/推算，需明确标注
    UNVERIFIED = "unverified"       # 未验证，不可用于最终报告


class DataCategory(str, Enum):
    """数据类别"""
    MACRO = "macro"           # 宏观数据（大盘指数、成交额等）
    SECTOR = "sector"         # 板块数据
    STOCK = "stock"           # 个股数据
    COMMODITY = "commodity"   # 商品数据
    POLICY = "policy"         # 政策/新闻数据


@dataclass
class DataSource:
    """数据来源记录"""
    name: str                       # 来源名称，如 "akshare", "Investing.com"
    url: Optional[str] = None       # 来源URL（如适用）
    fetch_time: Optional[str] = None # 获取时间 ISO格式


@dataclass
class DataPoint:
    """单个数据点，含完整血缘信息"""
    name: str                       # 数据名称，如 "沪指收盘价"
    value: Any                      # 数据值
    category: DataCategory          # 数据类别
    unit: Optional[str] = None      # 单位，如 "元", "%", "亿元"
    
    # 来源与验证
    sources: list[DataSource] = field(default_factory=list)
    confidence: ConfidenceLevel = ConfidenceLevel.UNVERIFIED
    
    # 时间信息
    data_date: Optional[str] = None  # 数据日期（数据本身对应的日期）
    fetch_date: Optional[str] = None # 获取日期
    
    # 验证状态
    cross_verified: bool = False    # 是否已交叉验证
    verification_notes: list[str] = field(default_factory=list)
    
    # 异常标记
    anomalies: list[str] = field(default_factory=list)
    
    def add_source(self, name: str, url: Optional[str] = None, 
                   fetch_time: Optional[str] = None) -> DataPoint:
        """添加数据来源"""
        self.sources.append(DataSource(name=name, url=url, fetch_time=fetch_time))
        return self
    
    def verify(self, other_value: Any, tolerance: float = 0.01) -> bool:
        """
        与其他来源的值进行交叉验证。
        tolerance: 允许的相对误差（默认1%）
        """
        if other_value is None:
            return False
        
        try:
            v1 = float(self.value)
            v2 = float(other_value)
            if v1 == 0 and v2 == 0:
                return True
            if v1 == 0 or v2 == 0:
                return False
            diff = abs(v1 - v2) / max(abs(v1), abs(v2))
            is_match = diff <= tolerance
            
            if is_match:
                self.cross_verified = True
                if self.confidence == ConfidenceLevel.UNVERIFIED:
                    self.confidence = ConfidenceLevel.VERIFIED
                self.verification_notes.append(
                    f"交叉验证通过: 本值={v1}, 对比值={v2}, 偏差={diff:.2%}"
                )
            else:
                self.anomalies.append(
                    f"交叉验证失败: 本值={v1}, 对比值={v2}, 偏差={diff:.2%}, 超出容差{tolerance:.2%}"
                )
            return is_match
        except (ValueError, TypeError):
            # 非数值型数据，直接字符串比较
            is_match = str(self.value) == str(other_value)
            if is_match:
                self.cross_verified = True
                self.verification_notes.append(f"交叉验证通过(字符串): '{self.value}' == '{other_value}'")
            else:
                self.anomalies.append(f"交叉验证失败(字符串): '{self.value}' != '{other_value}'")
            return is_match
    
    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "name": self.name,
            "value": self.value,
            "category": self.category.value,
            "unit": self.unit,
            "sources": [asdict(s) for s in self.sources],
            "confidence": self.confidence.value,
            "data_date": self.data_date,
            "fetch_date": self.fetch_date,
            "cross_verified": self.cross_verified,
            "verification_notes": self.verification_notes,
            "anomalies": self.anomalies,
        }


@dataclass
class ValidationReport:
    """单日数据验证报告"""
    report_date: str
    generated_at: str
    data_points: list[DataPoint] = field(default_factory=list)
    
    def add(self, dp: DataPoint) -> ValidationReport:
        self.data_points.append(dp)
        return self
    
    def get_by_category(self, category: DataCategory) -> list[DataPoint]:
        return [dp for dp in self.data_points if dp.category == category]
    
    def get_anomalies(self) -> list[DataPoint]:
        return [dp for dp in self.data_points if dp.anomalies]
    
    def get_unverified(self) -> list[DataPoint]:
        return [dp for dp in self.data_points if dp.confidence == ConfidenceLevel.UNVERIFIED]
    
    def summary(self) -> dict:
        total = len(self.data_points)
        verified = sum(1 for dp in self.data_points if dp.confidence == ConfidenceLevel.VERIFIED)
        single = sum(1 for dp in self.data_points if dp.confidence == ConfidenceLevel.SINGLE_SOURCE)
        stale = sum(1 for dp in self.data_points if dp.confidence == ConfidenceLevel.STALE)
        estimated = sum(1 for dp in self.data_points if dp.confidence == ConfidenceLevel.ESTIMATED)
        unverified = sum(1 for dp in self.data_points if dp.confidence == ConfidenceLevel.UNVERIFIED)
        anomalies = len(self.get_anomalies())
        
        return {
            "report_date": self.report_date,
            "generated_at": self.generated_at,
            "total_data_points": total,
            "verified": verified,
            "single_source": single,
            "stale": stale,
            "estimated": estimated,
            "unverified": unverified,
            "anomalies": anomalies,
            "pass_rate": f"{verified / total * 100:.1f}%" if total > 0 else "N/A",
        }
    
    def to_dict(self) -> dict:
        return {
            "report_date": self.report_date,
            "generated_at": self.generated_at,
            "summary": self.summary(),
            "data_points": [dp.to_dict() for dp in self.data_points],
        }
    
    def save(self, path: str) -> None:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)


# ============================================================
# 内置校验规则
# ============================================================

class DataValidator:
    """数据校验器，内置常见金融数据的合理性检查规则"""
    
    # A股个股价格合理范围（排除ST和异常波动）
    STOCK_PRICE_MIN = 0.5
    STOCK_PRICE_MAX = 5000.0
    
    # 涨跌幅合理范围
    DAILY_CHANGE_MIN = -20.0  # %
    DAILY_CHANGE_MAX = 20.0   # % (科创板/创业板可达20%)
    
    # 成交额合理范围
    DAILY_VOLUME_MIN = 0
    DAILY_VOLUME_MAX = 10_0000_0000_0000  # 10万亿（单日两市上限）
    
    # 碳酸锂价格历史范围（2024-2026）
    LITHIUM_PRICE_MIN = 50_000   # 元/吨
    LITHIUM_PRICE_MAX = 250_000  # 元/吨
    
    # 布伦特原油历史范围
    BRENT_OIL_MIN = 30.0   # 美元/桶
    BRENT_OIL_MAX = 150.0  # 美元/桶
    
    @staticmethod
    def validate_stock_price(price: float, stock_name: str = "") -> list[str]:
        """校验个股价格是否在合理范围"""
        anomalies = []
        if price < DataValidator.STOCK_PRICE_MIN:
            anomalies.append(f"{stock_name} 股价 {price} 低于最低阈值 {DataValidator.STOCK_PRICE_MIN}")
        if price > DataValidator.STOCK_PRICE_MAX:
            anomalies.append(f"{stock_name} 股价 {price} 高于最高阈值 {DataValidator.STOCK_PRICE_MAX}")
        return anomalies
    
    @staticmethod
    def validate_change_pct(pct: float, stock_name: str = "") -> list[str]:
        """校验涨跌幅是否在合理范围"""
        anomalies = []
        if pct < DataValidator.DAILY_CHANGE_MIN:
            anomalies.append(f"{stock_name} 涨跌幅 {pct}% 低于最低阈值 {DataValidator.DAILY_CHANGE_MIN}%")
        if pct > DataValidator.DAILY_CHANGE_MAX:
            anomalies.append(f"{stock_name} 涨跌幅 {pct}% 高于最高阈值 {DataValidator.DAILY_CHANGE_MAX}%")
        return anomalies
    
    @staticmethod
    def validate_index_value(index_name: str, value: float) -> list[str]:
        """校验大盘指数是否在历史合理范围"""
        anomalies = []
        # 沪指历史范围约 2440-6124
        if index_name == "上证指数" and (value < 2000 or value > 7000):
            anomalies.append(f"上证指数 {value} 超出历史合理范围 [2000, 7000]")
        if index_name == "深证成指" and (value < 6000 or value > 20000):
            anomalies.append(f"深证成指 {value} 超出历史合理范围 [6000, 20000]")
        if index_name == "创业板指" and (value < 1000 or value > 5000):
            anomalies.append(f"创业板指 {value} 超出历史合理范围 [1000, 5000]")
        return anomalies
    
    @staticmethod
    def validate_volume(volume: float) -> list[str]:
        """校验成交额是否在合理范围"""
        anomalies = []
        if volume < DataValidator.DAILY_VOLUME_MIN:
            anomalies.append(f"成交额 {volume} 为负数，异常")
        if volume > DataValidator.DAILY_VOLUME_MAX:
            anomalies.append(f"成交额 {volume} 超过阈值 {DataValidator.DAILY_VOLUME_MAX}")
        return anomalies
    
    @staticmethod
    def validate_lithium_price(price: float) -> list[str]:
        """校验碳酸锂价格是否在合理范围"""
        anomalies = []
        if price < DataValidator.LITHIUM_PRICE_MIN:
            anomalies.append(f"碳酸锂价格 {price} 低于历史最低 {DataValidator.LITHIUM_PRICE_MIN}")
        if price > DataValidator.LITHIUM_PRICE_MAX:
            anomalies.append(f"碳酸锂价格 {price} 高于历史最高 {DataValidator.LITHIUM_PRICE_MAX}")
        return anomalies
    
    @staticmethod
    def validate_brent_oil(price: float) -> list[str]:
        """校验布伦特原油价格是否在合理范围"""
        anomalies = []
        if price < DataValidator.BRENT_OIL_MIN:
            anomalies.append(f"布伦特油价 {price} 低于历史最低 {DataValidator.BRENT_OIL_MIN}")
        if price > DataValidator.BRENT_OIL_MAX:
            anomalies.append(f"布伦特油价 {price} 高于历史最高 {DataValidator.BRENT_OIL_MAX}")
        return anomalies


# ============================================================
# 快捷工具函数
# ============================================================

def create_verified_datapoint(
    name: str,
    value: Any,
    category: DataCategory,
    sources: list[tuple[str, Optional[str], Optional[str]]],
    unit: Optional[str] = None,
    data_date: Optional[str] = None,
    cross_values: Optional[list[Any]] = None,
    tolerance: float = 0.01,
) -> DataPoint:
    """
    快捷创建已验证的数据点。
    
    sources: list of (source_name, url, fetch_time)
    cross_values: 其他来源的对比值列表
    """
    dp = DataPoint(
        name=name,
        value=value,
        category=category,
        unit=unit,
        data_date=data_date,
        fetch_date=datetime.now().isoformat(),
    )
    
    # 添加来源
    for src_name, url, ftime in sources:
        dp.add_source(src_name, url, ftime)
    
    # 交叉验证
    if cross_values:
        all_match = True
        for cv in cross_values:
            if not dp.verify(cv, tolerance=tolerance):
                all_match = False
        if all_match and cross_values:
            dp.confidence = ConfidenceLevel.VERIFIED
        elif not dp.anomalies:
            dp.confidence = ConfidenceLevel.SINGLE_SOURCE
    else:
        dp.confidence = ConfidenceLevel.SINGLE_SOURCE
    
    return dp


def run_sanity_check(dp: DataPoint) -> DataPoint:
    """对数据点运行内置合理性检查"""
    validator = DataValidator()
    
    if dp.category == DataCategory.MACRO:
        if "指数" in dp.name or "沪指" in dp.name or "深成指" in dp.name or "创业板" in dp.name:
            dp.anomalies.extend(validator.validate_index_value(dp.name, float(dp.value)))
        if "成交" in dp.name or "成交额" in dp.name:
            dp.anomalies.extend(validator.validate_volume(float(dp.value)))
    
    elif dp.category == DataCategory.STOCK:
        if "收盘" in dp.name or "股价" in dp.name or "最新" in dp.name:
            dp.anomalies.extend(validator.validate_stock_price(float(dp.value), dp.name))
        if "涨幅" in dp.name or "涨跌" in dp.name:
            dp.anomalies.extend(validator.validate_change_pct(float(dp.value), dp.name))
    
    elif dp.category == DataCategory.COMMODITY:
        if "碳酸锂" in dp.name:
            dp.anomalies.extend(validator.validate_lithium_price(float(dp.value)))
        if "原油" in dp.name or "布伦特" in dp.name:
            dp.anomalies.extend(validator.validate_brent_oil(float(dp.value)))
    
    # 如果有异常，降低置信度
    if dp.anomalies and dp.confidence == ConfidenceLevel.VERIFIED:
        dp.confidence = ConfidenceLevel.SINGLE_SOURCE
        dp.verification_notes.append("合理性检查发现异常，置信度降级")
    
    return dp
