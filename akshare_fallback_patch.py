"""akshare 东方财富接口 fallback：在东方财富接口不可用时，自动切换到新浪接口。"""

import akshare as ak
import pandas as pd

# 保存原始函数
_original_stock_zh_a_hist = ak.stock_zh_a_hist
_original_stock_zh_a_spot_em = ak.stock_zh_a_spot_em
_original_stock_zh_index_spot_em = ak.stock_zh_index_spot_em


def _get_symbol_prefix(symbol: str) -> str:
    if symbol.startswith(("60", "68", "51", "52")):
        return "sh"
    return "sz"


def stock_zh_a_hist_sina(symbol: str, period: str = "daily", start_date: str = "", end_date: str = "", adjust: str = ""):
    """使用 stock_zh_a_daily（新浪接口）替代 stock_zh_a_hist（东方财富接口）。"""
    try:
        prefix = _get_symbol_prefix(symbol)
        df = ak.stock_zh_a_daily(symbol=f"{prefix}{symbol}", start_date=start_date, end_date=end_date, adjust=adjust)
    except Exception:
        return _original_stock_zh_a_hist(symbol=symbol, period=period, start_date=start_date, end_date=end_date, adjust=adjust)

    if df is None or df.empty:
        return _original_stock_zh_a_hist(symbol=symbol, period=period, start_date=start_date, end_date=end_date, adjust=adjust)

    df = df.copy()
    # 计算涨跌幅、涨跌额、振幅（兼容 stock_zh_a_hist 格式）
    df["涨跌幅"] = ((df["close"] - df["close"].shift(1)) / df["close"].shift(1) * 100).round(2)
    df["涨跌额"] = (df["close"] - df["close"].shift(1)).round(2)
    df["振幅"] = ((df["high"] - df["low"]) / df["low"] * 100).round(2)

    rename_map = {
        "date": "日期",
        "open": "开盘",
        "high": "最高",
        "low": "最低",
        "close": "收盘",
        "volume": "成交量",
        "amount": "成交额",
        "turnover": "换手率",
    }
    return df.rename(columns=rename_map)


def stock_zh_a_spot_em_sina():
    """使用 stock_zh_a_spot（新浪接口）替代 stock_zh_a_spot_em（东方财富接口）。"""
    try:
        df = ak.stock_zh_a_spot()
    except Exception:
        return _original_stock_zh_a_spot_em()

    if df is None or df.empty:
        return _original_stock_zh_a_spot_em()

    # 新浪接口代码列带 sh/sz 前缀，需要去掉以兼容现有代码
    df = df.copy()
    if "代码" in df.columns:
        df["代码"] = df["代码"].str.replace(r"^(sh|sz|bj)", "", regex=True)
    return df


def stock_zh_index_spot_em_sina():
    """使用 stock_zh_index_daily（新浪接口）替代 stock_zh_index_spot_em（东方财富接口）。"""
    try:
        # 尝试获取上证指数最新数据
        df = ak.stock_zh_index_daily(symbol="sh000001")
        if df is not None and not df.empty:
            latest = df.iloc[-1:].copy()
            # 构造与 stock_zh_index_spot_em 近似的列名
            latest["代码"] = "000001"
            latest["名称"] = "上证指数"
            latest["最新价"] = latest["close"]
            latest["涨跌幅"] = ((latest["close"] - latest["close"].shift(1)) / latest["close"].shift(1) * 100).round(2).iloc[-1]
            return latest
    except Exception:
        pass
    return _original_stock_zh_index_spot_em()


def apply_patch():
    ak.stock_zh_a_hist = stock_zh_a_hist_sina
    ak.stock_zh_a_spot_em = stock_zh_a_spot_em_sina
    ak.stock_zh_index_spot_em = stock_zh_index_spot_em_sina
