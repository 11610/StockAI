#!/usr/bin/env python3
"""
V4 数据对齐与特征工程管道

功能:
  1. 拉取历史指数日线数据
  2. 拉取宏观因子数据（月频）
  3. 拉取市场数据（融资余额等日频）
  4. 数据对齐：月频因子按发布日期对齐到交易日
  5. 特征变换：同比/环比/稳健z-score/脉冲项

输出:
  data/v4/factor_panel.csv  (日频因子面板)
  data/v4/index_returns.csv (指数未来收益标签)
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path("D:/StockAI")
V4_DIR = PROJECT_ROOT / "data" / "v4"
V4_DIR.mkdir(parents=True, exist_ok=True)

# 指数代码
INDEX_CODES = {
    "000001.SH": "上证指数",
    "399006.SZ": "创业板指",
    "000688.SH": "科创50",
    "000300.SH": "沪深300",
}

# 宏观因子配置
MACRO_FACTORS = {
    "社会融资规模增量": {"freq": "M", "direction": "正向"},
    "M2货币供应同比": {"freq": "M", "direction": "正向"},
    "M1货币供应同比": {"freq": "M", "direction": "正向"},
    "居民消费价格指数": {"freq": "M", "direction": "反向"},
    "工业生产者出厂价格指数": {"freq": "M", "direction": "正向"},
    "采购经理人指数": {"freq": "M", "direction": "正向"},
}


def fetch_index_data(start_date: str, end_date: str) -> pd.DataFrame:
    """拉取指数日线数据"""
    try:
        import akshare as ak
    except ImportError:
        print("[ERROR] akshare未安装: pip install akshare")
        sys.exit(1)

    all_data = []
    for code, name in INDEX_CODES.items():
        try:
            symbol = code.split(".")[0]
            df = ak.index_zh_a_hist(symbol=symbol, period="daily",
                                    start_date=start_date.replace("-", ""),
                                    end_date=end_date.replace("-", ""))
            if df is not None and not df.empty:
                df = df.rename(columns={
                    "日期": "date", "开盘": "open", "收盘": "close",
                    "最高": "high", "最低": "low", "涨跌幅": "change_pct"
                })
                df["date"] = pd.to_datetime(df["date"])
                df["index_code"] = code
                df["index_name"] = name
                all_data.append(df[["date", "index_code", "index_name", "close", "change_pct"]])
        except Exception as e:
            print(f"[WARN] 拉取{name}失败: {e}")

    if not all_data:
        return pd.DataFrame()
    return pd.concat(all_data, ignore_index=True)


def fetch_macro_data(start_date: str, end_date: str) -> pd.DataFrame:
    """拉取宏观因子数据（简化版，使用akshare）"""
    try:
        import akshare as ak
    except ImportError:
        return pd.DataFrame()

    all_factors = []

    # CPI
    try:
        df = ak.macro_china_cpi()
        if df is not None and not df.empty:
            df = df.reset_index()
            df = df.rename(columns={"index": "date", "全国-当月": "CPI同比"})
            df["date"] = pd.to_datetime(df["date"])
            df["factor"] = "CPI同比"
            df["value"] = pd.to_numeric(df["CPI同比"], errors="coerce")
            all_factors.append(df[["date", "factor", "value"]])
    except Exception as e:
        print(f"[WARN] CPI数据拉取失败: {e}")

    # PPI
    try:
        df = ak.macro_china_ppi()
        if df is not None and not df.empty:
            df = df.reset_index()
            df = df.rename(columns={"index": "date", "当月": "PPI同比"})
            df["date"] = pd.to_datetime(df["date"])
            df["factor"] = "PPI同比"
            df["value"] = pd.to_numeric(df["PPI同比"], errors="coerce")
            all_factors.append(df[["date", "factor", "value"]])
    except Exception as e:
        print(f"[WARN] PPI数据拉取失败: {e}")

    # PMI
    try:
        df = ak.macro_china_pmi()
        if df is not None and not df.empty:
            df = df.reset_index()
            df = df.rename(columns={"index": "date", "制造业-值": "PMI"})
            df["date"] = pd.to_datetime(df["date"])
            df["factor"] = "PMI"
            df["value"] = pd.to_numeric(df["PMI"], errors="coerce")
            all_factors.append(df[["date", "factor", "value"]])
    except Exception as e:
        print(f"[WARN] PMI数据拉取失败: {e}")

    # M2
    try:
        df = ak.macro_china_m2()
        if df is not None and not df.empty:
            df = df.reset_index()
            df = df.rename(columns={"index": "date", "M2-同比": "M2同比"})
            df["date"] = pd.to_datetime(df["date"])
            df["factor"] = "M2同比"
            df["value"] = pd.to_numeric(df["M2同比"], errors="coerce")
            all_factors.append(df[["date", "factor", "value"]])
    except Exception as e:
        print(f"[WARN] M2数据拉取失败: {e}")

    if not all_factors:
        return pd.DataFrame()
    return pd.concat(all_factors, ignore_index=True)


def fetch_market_factors(start_date: str, end_date: str) -> pd.DataFrame:
    """拉取市场日频因子"""
    try:
        import akshare as ak
    except ImportError:
        return pd.DataFrame()

    all_factors = []

    # 融资余额
    try:
        df = ak.stock_margin_sse(start_date=start_date.replace("-", ""),
                                  end_date=end_date.replace("-", ""))
        if df is not None and not df.empty:
            df = df.rename(columns={"日期": "date", "融资余额": "value"})
            df["date"] = pd.to_datetime(df["date"])
            df["factor"] = "融资余额"
            df["value"] = pd.to_numeric(df["value"], errors="coerce")
            all_factors.append(df[["date", "factor", "value"]])
    except Exception as e:
        print(f"[WARN] 融资余额拉取失败: {e}")

    # 北向资金（简化：使用沪股通+深股通）
    try:
        df = ak.stock_hsgt_hist_em(symbol="北向资金")
        if df is not None and not df.empty:
            df = df.rename(columns={"日期": "date", "净流入": "value"})
            df["date"] = pd.to_datetime(df["date"])
            df = df[(df["date"] >= start_date) & (df["date"] <= end_date)]
            df["factor"] = "北向资金净流入"
            df["value"] = pd.to_numeric(df["value"], errors="coerce")
            all_factors.append(df[["date", "factor", "value"]])
    except Exception as e:
        print(f"[WARN] 北向资金拉取失败: {e}")

    if not all_factors:
        return pd.DataFrame()
    return pd.concat(all_factors, ignore_index=True)


def align_factors_to_daily(macro_df: pd.DataFrame, trading_days: pd.DatetimeIndex) -> pd.DataFrame:
    """将月频宏观因子对齐到交易日（point-in-time）

    规则：月频数据在发布后的第一个交易日生效，持有到下一个数据发布
    """
    if macro_df.empty:
        return pd.DataFrame()

    # 获取所有因子类型
    factors = macro_df["factor"].unique()

    aligned_list = []
    for factor in factors:
        fdf = macro_df[macro_df["factor"] == factor].sort_values("date")
        if fdf.empty:
            continue

        # 创建日频序列，按发布日期对齐
        daily_values = []
        for trade_day in trading_days:
            # 找到该交易日之前最新的因子值
            available = fdf[fdf["date"] <= trade_day]
            if available.empty:
                daily_values.append(np.nan)
            else:
                daily_values.append(available.iloc[-1]["value"])

        aligned = pd.DataFrame({
            "date": trading_days,
            "factor": factor,
            "value": daily_values,
        })
        aligned_list.append(aligned)

    if not aligned_list:
        return pd.DataFrame()
    return pd.concat(aligned_list, ignore_index=True)


def create_features(factor_df: pd.DataFrame, window: int = 60) -> pd.DataFrame:
    """特征变换：同比/环比/稳健z-score/脉冲项"""
    if factor_df.empty:
        return pd.DataFrame()

    results = []
    for factor in factor_df["factor"].unique():
        fdf = factor_df[factor_df["factor"] == factor].sort_values("date").copy()
        fdf = fdf.reset_index(drop=True)

        # 同比（需要至少12个月数据，简化用lag 252交易日）
        fdf["yoy"] = fdf["value"] / fdf["value"].shift(252) - 1

        # 环比（lag 21交易日≈1月）
        fdf["mom"] = fdf["value"] / fdf["value"].shift(21) - 1

        # 稳健z-score（滚动窗口）
        rolling_median = fdf["value"].rolling(window=window, min_periods=10).median()
        rolling_mad = fdf["value"].rolling(window=window, min_periods=10).apply(
            lambda x: np.median(np.abs(x - np.median(x))), raw=True
        )
        fdf["zscore"] = (fdf["value"] - rolling_median) / (1.4826 * rolling_mad + 1e-8)

        # 脉冲项
        fdf["pulse"] = fdf["value"] - rolling_median

        results.append(fdf)

    if not results:
        return pd.DataFrame()
    return pd.concat(results, ignore_index=True)


def create_return_labels(index_df: pd.DataFrame, horizons: list[int] = None) -> pd.DataFrame:
    """创建未来收益标签"""
    if horizons is None:
        horizons = [5, 20, 60]

    results = []
    for code in index_df["index_code"].unique():
        df = index_df[index_df["index_code"] == code].sort_values("date").copy()
        df = df.reset_index(drop=True)

        for h in horizons:
            df[f"ret_{h}d"] = df["close"].shift(-h) / df["close"] - 1
            df[f"label_up_{h}d"] = (df[f"ret_{h}d"] > 0).astype(int)

        results.append(df)

    if not results:
        return pd.DataFrame()
    return pd.concat(results, ignore_index=True)


def build_factor_panel(start_date: str = None, end_date: str = None, lookback_years: int = 2) -> tuple[pd.DataFrame, pd.DataFrame]:
    """构建完整的因子面板和收益标签

    Returns:
        (factor_panel_df, index_return_df)
    """
    if end_date is None:
        end_date = datetime.now().strftime("%Y-%m-%d")
    if start_date is None:
        start_date = (datetime.now() - timedelta(days=lookback_years * 365)).strftime("%Y-%m-%d")

    print(f"[V4 Data] 构建因子面板: {start_date} ~ {end_date}")

    # 1. 拉取指数数据
    print("[V4 Data] 1/4 拉取指数日线...")
    index_df = fetch_index_data(start_date, end_date)
    if index_df.empty:
        print("[ERROR] 指数数据拉取失败")
        return pd.DataFrame(), pd.DataFrame()
    trading_days = pd.to_datetime(index_df["date"].unique())
    trading_days = trading_days.sort_values()

    # 2. 拉取宏观因子
    print("[V4 Data] 2/4 拉取宏观因子...")
    macro_df = fetch_macro_data(start_date, end_date)

    # 3. 拉取市场因子
    print("[V4 Data] 3/4 拉取市场因子...")
    market_df = fetch_market_factors(start_date, end_date)

    # 4. 对齐到日频
    print("[V4 Data] 4/4 数据对齐与特征工程...")
    aligned_macro = align_factors_to_daily(macro_df, trading_days)

    # 合并所有因子
    all_factors = pd.concat([aligned_macro, market_df], ignore_index=True)

    # 特征变换
    factor_panel = create_features(all_factors, window=60)

    # 创建收益标签
    index_returns = create_return_labels(index_df, horizons=[5, 20, 60])

    # 保存
    factor_panel.to_csv(V4_DIR / "factor_panel.csv", index=False, encoding="utf-8-sig")
    index_returns.to_csv(V4_DIR / "index_returns.csv", index=False, encoding="utf-8-sig")

    print(f"[V4 Data] 完成: 因子面板 {len(factor_panel)} 行, 指数收益 {len(index_returns)} 行")
    return factor_panel, index_returns


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="V4数据管道")
    parser.add_argument("--start-date", help="开始日期 YYYY-MM-DD")
    parser.add_argument("--end-date", help="结束日期 YYYY-MM-DD")
    parser.add_argument("--lookback-years", type=int, default=2, help="回溯年数")
    args = parser.parse_args()

    build_factor_panel(args.start_date, args.end_date, args.lookback_years)
