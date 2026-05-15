"""akshare 失败时的浏览器降级抓取方案，基于 Playwright request API。

本模块提供三类数据的降级获取能力：
1. 个股历史K线（东方财富公开接口）
2. 行业板块列表（东方财富公开接口）
3. 个股公告/新闻标题（东方财富公告接口）

所有函数均在异常时返回空结果，不阻断上层流程。
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import List

import pandas as pd
from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 常量定义：URL 模板、字段映射、超时
# ---------------------------------------------------------------------------

# 个股K线：东方财富历史行情接口
# market: 0=深市, 1=沪市; klines 格式: "日期,开盘,收盘,最低,最高,成交量,成交额,振幅,涨跌幅,涨跌额,换手率"
_KLINE_URL_TEMPLATE = (
    "https://push2his.eastmoney.com/api/qt/stock/kline/get"
    "?secid={market}.{code}"
    "&fields1=f1,f2,f3,f4,f5,f6"
    "&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"
    "&klt=101&fqt=1&beg={start}&end={end}"
)

# 行业板块列表：主站与备用站（部分网络环境主站会被断开连接）
_SECTOR_URL_PRIMARY = (
    "https://push2.eastmoney.com/api/qt/clist/get"
    "?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f3"
    "&fs=m:90+t:2+f:!50"
    "&fields=f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f128,f136,f140,f141"
)
_SECTOR_URL_FALLBACK = (
    "http://push2delay.eastmoney.com/api/qt/clist/get"
    "?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f3"
    "&fs=m:90+t:2+f:!50"
    "&fields=f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f128,f136,f140,f141"
)

# 个股公告/新闻标题（公告是A股最重要的一类新闻）
_NEWS_URL_TEMPLATE = (
    "https://np-anotice-stock.eastmoney.com/api/security/ann"
    "?page_size={limit}&page_index=1&ann_type=A&stock_list={code}"
)

# 指数实时行情：东方财富行情接口
# secid 格式: {market}.{code}，market=1 沪市, 0 深市
_INDEX_SPOT_URL_TEMPLATE = (
    "https://push2.eastmoney.com/api/qt/stock/get"
    "?secid={market}.{code}&fields=f43,f44,f45,f46,f47,f48,f57,f58,f60,f170"
)

# 融资融券余额：东方财富接口
_MARGIN_BALANCE_URL = (
    "https://datacenter-web.eastmoney.com/api/data/v1/get"
    "?reportName=RPTA_WEB_RZRQJB&columns=ALL"
    "&filter=(date%3D%27{trade_date}%27)"
    "&pageNumber=1&pageSize=1"
)

# 指数字段映射
_INDEX_FIELD_MAP = {
    "f43": "最新价",
    "f44": "最高价",
    "f45": "最低价",
    "f46": "开盘价",
    "f47": "成交量",
    "f48": "成交额",
    "f57": "代码",
    "f58": "名称",
    "f60": "昨收",
    "f170": "涨跌幅",
}

_REQUEST_TIMEOUT_MS = 30_000
_KLINE_DAYS_DEFAULT = 180
_NEWS_LIMIT_DEFAULT = 15

_KLINE_COLUMNS = [
    "日期", "开盘", "收盘", "最低", "最高",
    "成交量", "成交额", "振幅", "涨跌幅", "涨跌额", "换手率",
]

_SECTOR_FIELD_MAP = {
    "f12": "板块代码",
    "f14": "板块名称",
    "f3": "涨跌幅",
    "f2": "最新价",
    "f4": "涨跌额",
    "f5": "成交量",
    "f6": "成交额",
    "f7": "振幅",
    "f8": "换手率",
    "f9": "市盈率",
    "f10": "市净率",
    "f128": "领涨股",
    "f140": "领涨股代码",
    "f136": "领涨股涨跌幅",
}


# ---------------------------------------------------------------------------
# 内部辅助函数
# ---------------------------------------------------------------------------

def _get_market(code: str) -> str:
    """根据股票代码判断所属市场：1=沪市，0=深市。"""
    if code.startswith("6"):
        return "1"
    return "0"


def _safe_float(value: str | float | None) -> float | None:
    """安全地将值转为 float，失败返回 None（兼容空串、None、横线等）。"""
    if value is None or value == "" or value == "-":
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        return None


def _request_json(url: str) -> dict | None:
    """使用 Playwright request API 获取 JSON，失败返回 None。"""
    try:
        with sync_playwright() as p:
            request = p.request.new_context()
            response = request.get(url, timeout=_REQUEST_TIMEOUT_MS)
            if response.status != 200:
                logger.warning("[browser_scraper] HTTP %s: %s", response.status, url)
                return None
            return response.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("[browser_scraper] 请求异常: %s | %s", url, exc)
        return None


# ---------------------------------------------------------------------------
# 公开接口
# ---------------------------------------------------------------------------

def fetch_stock_history_playwright(code: str, days: int = _KLINE_DAYS_DEFAULT) -> pd.DataFrame:
    """抓取个股历史日K线。

    参数
    ----------
    code : str
        个股代码，如 ``600519``。
    days : int, default 180
        回溯交易日天数。

    返回
    -------
    pd.DataFrame
        列：日期、开盘、收盘、最低、最高、成交量、成交额、振幅、涨跌幅、涨跌额、换手率。
        失败时返回空 DataFrame。
    """
    try:
        market = _get_market(code)
        end = datetime.now()
        beg = end - timedelta(days=days)
        url = _KLINE_URL_TEMPLATE.format(
            market=market,
            code=code,
            start=beg.strftime("%Y%m%d"),
            end=end.strftime("%Y%m%d"),
        )

        payload = _request_json(url)
        if payload is None:
            return pd.DataFrame(columns=_KLINE_COLUMNS)

        raw_klines = (
            payload.get("data", {}) or {}
        ).get("klines", [])
        if not raw_klines:
            logger.warning("[browser_scraper] %s K线数据为空", code)
            return pd.DataFrame(columns=_KLINE_COLUMNS)

        rows = []
        for line in raw_klines:
            parts = line.split(",")
            if len(parts) != len(_KLINE_COLUMNS):
                continue
            rows.append(parts)

        df = pd.DataFrame(rows, columns=_KLINE_COLUMNS)
        # 数值列转换
        numeric_cols = _KLINE_COLUMNS[1:]
        for col in numeric_cols:
            df[col] = df[col].apply(_safe_float)
        df["日期"] = pd.to_datetime(df["日期"], errors="coerce")
        return df

    except Exception as exc:  # noqa: BLE001
        logger.warning("[browser_scraper] fetch_stock_history_playwright 异常: %s", exc)
        return pd.DataFrame(columns=_KLINE_COLUMNS)


def fetch_sector_boards_playwright() -> pd.DataFrame:
    """抓取行业板块列表。

    返回
    -------
    pd.DataFrame
        列：板块代码、板块名称、涨跌幅、最新价、涨跌额、成交量、成交额、
            振幅、换手率、市盈率、市净率、领涨股、领涨股代码、领涨股涨跌幅。
        失败时返回空 DataFrame。
    """
    try:
        # 先尝试主站，失败则降级到备用站
        urls = [_SECTOR_URL_PRIMARY, _SECTOR_URL_FALLBACK]
        payload = None
        for url in urls:
            payload = _request_json(url)
            if payload is not None:
                break

        if payload is None:
            return pd.DataFrame()

        raw_list = (
            payload.get("data", {}) or {}
        ).get("diff", [])
        if not raw_list:
            logger.warning("[browser_scraper] 板块列表为空")
            return pd.DataFrame()

        df = pd.DataFrame(raw_list)
        # 只保留需要的字段并重命名
        keep = [k for k in _SECTOR_FIELD_MAP if k in df.columns]
        df = df[keep].rename(columns=_SECTOR_FIELD_MAP)

        # 数值转换
        numeric_cols = ["涨跌幅", "最新价", "涨跌额", "成交量", "成交额",
                        "振幅", "换手率", "市盈率", "市净率", "领涨股涨跌幅"]
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")

        return df

    except Exception as exc:  # noqa: BLE001
        logger.warning("[browser_scraper] fetch_sector_boards_playwright 异常: %s", exc)
        return pd.DataFrame()


def fetch_stock_news_playwright(code: str, limit: int = _NEWS_LIMIT_DEFAULT) -> List[str]:
    """抓取个股公告/新闻标题列表。

    参数
    ----------
    code : str
        个股代码，如 ``600519``。
    limit : int, default 15
        最大返回条数。

    返回
    -------
    List[str]
        公告/新闻标题列表，失败返回空列表。
    """
    try:
        url = _NEWS_URL_TEMPLATE.format(code=code, limit=limit)
        payload = _request_json(url)
        if payload is None:
            return []

        raw_list = (
            payload.get("data", {}) or {}
        ).get("list", [])
        if not raw_list:
            logger.warning("[browser_scraper] %s 公告列表为空", code)
            return []

        titles = []
        for item in raw_list[:limit]:
            title = item.get("title") or item.get("title_ch")
            if title and isinstance(title, str):
                titles.append(title.strip())
        return titles

    except Exception as exc:  # noqa: BLE001
        logger.warning("[browser_scraper] fetch_stock_news_playwright 异常: %s", exc)
        return []


# ---------------------------------------------------------------------------
# 宏观数据浏览器降级接口（新增）
# ---------------------------------------------------------------------------

# 指数代码 → market 映射
_INDEX_MARKET_MAP = {
    "000001": "1",   # 上证指数
    "000300": "1",   # 沪深300
    "932000": "0",   # 中证2000
    "399001": "0",   # 深证成指
    "399006": "0",   # 创业板指
}


def fetch_index_spot_playwright() -> pd.DataFrame:
    """抓取主要A股指数实时行情（东方财富）。

    返回
    -------
    pd.DataFrame
        列: 代码, 名称, 最新价, 涨跌幅, 成交量, 成交额。
        失败时返回空 DataFrame。
    """
    rows = []
    for code in ("000001", "000300", "932000"):
        market = _INDEX_MARKET_MAP.get(code, "1")
        url = _INDEX_SPOT_URL_TEMPLATE.format(market=market, code=code)
        payload = _request_json(url)
        if payload is None:
            continue
        data = (payload.get("data", {}) or {})
        if not data:
            continue
        # 解析字段
        name = data.get("f58", "")
        price = _safe_float(data.get("f43"))
        if price is not None and price > 10000:
            # 东财部分字段返回的是*100的整数
            price = price / 100
        pct = _safe_float(data.get("f170"))
        if pct is not None and pct > 1000:
            pct = pct / 100
        vol = _safe_float(data.get("f47"))
        amt = _safe_float(data.get("f48"))
        rows.append({
            "代码": code,
            "名称": name,
            "最新价": price,
            "涨跌幅": pct,
            "成交量": vol,
            "成交额": amt,
        })

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def fetch_margin_balance_playwright(trade_date: str | None = None) -> dict | None:
    """抓取沪深两市融资融券余额（东方财富数据中心）。

    参数
    ----------
    trade_date : str | None
        交易日期，格式 YYYY-MM-DD。为 None 时取最近交易日。

    返回
    -------
    dict | None
        {"trade_date": str, "total_margin": float, "unit": "亿元"}
        失败时返回 None。
    """
    if trade_date is None:
        trade_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    url = _MARGIN_BALANCE_URL.format(trade_date=trade_date)
    payload = _request_json(url)
    if payload is None:
        return None

    raw_list = (
        payload.get("result", {}) or {}
    ).get("data", [])
    if not raw_list:
        return None

    item = raw_list[0]
    # 字段名可能随接口版本变化，做容错
    margin = (
        _safe_float(item.get("rzrqjye"))
        or _safe_float(item.get("融资融券余额"))
        or _safe_float(item.get("RZRQJYE"))
    )
    if margin is None:
        return None

    return {
        "trade_date": trade_date,
        "total_margin": round(margin / 1e8, 2),
        "unit": "亿元",
    }
