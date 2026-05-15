"""Macro analyst service wrappers for the agent workspace."""

from __future__ import annotations

import json
import time
from dataclasses import asdict
from datetime import date, timedelta
from typing import Any, Callable, Dict, Optional, TypeVar

import akshare as ak
import pandas as pd

from agent_runtime.analysis_logging import ProcessContext
from agent_runtime.browser_scraper import fetch_index_spot_playwright, fetch_margin_balance_playwright
from analysis.trading_calendar import get_previous_trade_day
from analysis.ultimate_strategy import MacroFilter, MacroResult


T = TypeVar("T")

# === 宏观评级阈值 ===
RATING_BULLISH_THRESHOLD = 0.75
RATING_BEARISH_THRESHOLD = 0.35

# === 融资融券回查额外天数 ===
MARGIN_LOOKBACK_EXTRA = 8


def _akshare_call_with_retry(
    func: Callable[..., T],
    *args: Any,
    max_retries: int = 3,
    base_delay: float = 1.0,
    context: Optional[ProcessContext] = None,
    error_key: Optional[str] = None,
    **kwargs: Any,
) -> Optional[T]:
    """调用 akshare 接口，对网络/连接错误进行指数退避重试。

    可重试异常：OSError, TimeoutError, ConnectionError（含 RemoteDisconnected）。
    非网络异常（如参数错误、解析错误）不重试，直接记录后返回 None。
    """
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries):
        try:
            return func(*args, **kwargs)
        except (OSError, TimeoutError, ConnectionError) as exc:
            last_exc = exc
            if attempt < max_retries - 1:
                delay = base_delay * (2 ** attempt)
                time.sleep(delay)
        except Exception as exc:
            last_exc = exc
            break

    if context is not None and error_key:
        context.log_error(
            service="macro_analyst",
            stage="data_fetch",
            error=last_exc,
            error_key=error_key,
            impact=f"{func.__name__} 在 {max_retries} 次重试后仍失败",
        )
    return None


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(str(value).replace("%", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _rating_from_alpha(alpha: float) -> str:
    if alpha >= RATING_BULLISH_THRESHOLD:
        return "偏多"
    if alpha <= RATING_BEARISH_THRESHOLD:
        return "偏空"
    return "中性"


_EMOTION_STAGE_MAP = {
    "ice": "冰点",
    "stabilize": "起稳",
    "soft": "回软",
    "hot": "火热",
    "overheat": "过热",
    "ebb": "退潮",
}


def _emotion_stage_cn(stage: str) -> str:
    return _EMOTION_STAGE_MAP.get(stage, stage)


def _bull_prob_interval(bullish_prob: float) -> str:
    """将 bullish_prob (0~1) 映射为概率区间字符串。"""
    bp = round(bullish_prob * 100)
    low = max(0, bp - 5)
    high = min(100, bp + 5)
    return f"{low}% ~ {high}%"


def _neutral_prob_interval(bullish_prob: float) -> str:
    bp = round(bullish_prob * 100)
    # 中性区间大致在 30~50 之间
    low = max(20, 50 - bp // 2)
    high = min(60, 50 + bp // 3)
    return f"{low}% ~ {high}%"


def _bear_prob_interval(bullish_prob: float) -> str:
    bp = round(bullish_prob * 100)
    low = max(0, 100 - bp - 25)
    high = min(100, 100 - bp - 5)
    return f"{low}% ~ {high}%"


def _build_key_drivers(payload: Dict[str, Any]) -> List[str]:
    """基于采集数据生成 2~3 条关键驱动，覆盖五维框架。"""
    drivers: List[str] = []
    details = payload.get("details", {})

    # 维度1: 国内景气与通胀
    ppi = details.get("ppi")
    m2 = details.get("m2_growth")
    if ppi is not None and not (isinstance(ppi, float) and str(ppi) == "nan"):
        drivers.append(f"PPI同比 {ppi}% [akshare]，国内工业品价格信号 {'改善' if ppi > -2 else '承压'}")
    elif m2 is not None and not (isinstance(m2, float) and str(m2) == "nan"):
        drivers.append(f"M2同比 {m2}% [akshare]，货币供应量 {'扩张' if m2 > 8 else '收敛'}")
    else:
        drivers.append("国内景气与通胀数据（PPI/M2）获取失败，宏观基本面能见度受限 [数据缺失]")

    # 维度2/5: A股杠杆与情绪
    margin = details.get("margin_total_bn")
    zt = details.get("sealed_zt_count")
    dt = details.get("sealed_dt_count")
    sh_pct = details.get("sh_index_pct")
    vol_ratio = details.get("vol_ratio")
    emotion = payload.get("emotion_stage", "stabilize")
    emotion_cn = _emotion_stage_cn(emotion)

    emotion_parts = []
    if margin is not None:
        emotion_parts.append(f"融资余额约{margin}亿元")
    if zt is not None and dt is not None:
        emotion_parts.append(f"涨停{zt}家/跌停{dt}家")
    if sh_pct is not None:
        emotion_parts.append(f"上证涨跌{sh_pct:+.2f}%")
    if vol_ratio is not None:
        emotion_parts.append(f"量比{vol_ratio}")
    emotion_str = "，".join(emotion_parts) if emotion_parts else "情绪数据不完整"
    drivers.append(f"A股情绪处于'{emotion_cn}'阶段：{emotion_str} [akshare/tushare]")

    # 维度3/4: 外部流动性与商品周期（若数据缺失则标注）
    # 由于当前 service 未采集美联储/商品数据，用数据缺失标注
    fed_rate = details.get("fed_rate")
    if fed_rate is not None:
        drivers.append(f"美联储利率 {fed_rate}% [akshare]，外部流动性环境 {'收紧' if fed_rate > 4 else '宽松'}")
    else:
        drivers.append("外部流动性（美联储利率）与商品周期数据未在当前采集周期覆盖 [数据缺失]")

    return drivers[:3]


def _build_key_risks(payload: Dict[str, Any]) -> List[str]:
    """基于采集数据生成 2~3 条关键风险。"""
    risks: List[str] = []
    details = payload.get("details", {})
    alpha = payload.get("alpha", 0.5)

    # 风险1: 数据缺失
    missing = []
    if details.get("ppi") is None or (isinstance(details.get("ppi"), float) and str(details.get("ppi")) == "nan"):
        missing.append("PPI")
    if details.get("m2_growth") is None or (isinstance(details.get("m2_growth"), float) and str(details.get("m2_growth")) == "nan"):
        missing.append("M2")
    if details.get("sh_index_realtime") is None:
        missing.append("上证实时行情")
    index_src = details.get("index_data_source", "none")
    if index_src == "none":
        missing.append("指数数据源")
    if missing:
        risks.append(f"关键宏观数据缺失：{', '.join(missing)}，导致宏观评分能见度下降")

    # 风险2: 情绪/量能风险
    vol_ratio = details.get("vol_ratio", 1.0)
    zt = details.get("sealed_zt_count", 0)
    dt = details.get("sealed_dt_count", 0)
    if vol_ratio is not None and vol_ratio < 0.5:
        risks.append(f"成交量极度萎缩（量比{vol_ratio}），市场流动性不足，情绪可能向冰点滑落")
    elif dt is not None and zt is not None and dt > 20 and dt / (zt + 1e-6) > 3:
        risks.append(f"跌停家数({dt})远多于涨停({zt})，亏钱效应显著，情绪退潮风险加大")
    else:
        risks.append("当前涨停/跌停比尚属正常，但需警惕外部流动性突变或政策超预期收紧")

    # 风险3: 宏观评分偏低
    if alpha <= RATING_BEARISH_THRESHOLD:
        risks.append(f"宏观评分偏低（alpha={alpha}），流动性信号仅{payload.get('liquidity_signals', 0)}个，系统性机会有限")
    else:
        risks.append("M2、PPI等核心宏观变量若后续继续走弱，可能进一步压低宏观评分与仓位系数")

    return risks[:3]


def collect_realtime_index_snapshot(context: Optional[ProcessContext] = None) -> Dict[str, Dict[str, Optional[float]]]:
    snapshot: Dict[str, Dict[str, Optional[float]]] = {
        "sh000001": {"code": "000001", "name": "上证指数", "price": None, "pct": None},
        "hs300": {"code": "000300", "name": "沪深300", "price": None, "pct": None},
        "zz2000": {"code": "932000", "name": "中证2000", "price": None, "pct": None},
    }

    index_df = _akshare_call_with_retry(
        ak.stock_zh_index_spot_em,
        max_retries=3, base_delay=1.0,
        context=context, error_key="akshare_index_spot",
    )
    if index_df is None:
        # akshare 失败时降级到浏览器抓取
        try:
            index_df = fetch_index_spot_playwright()
            if context is not None:
                context.log_error(
                    service="macro_analyst",
                    stage="data_fetch",
                    error=Exception("akshare_index_spot_failed_browser_fallback"),
                    error_key="browser_index_spot_fallback",
                    impact="akshare 指数行情获取失败，已降级到浏览器抓取",
                )
        except Exception as exc:
            if context is not None:
                context.log_error(
                    service="macro_analyst",
                    stage="data_fetch",
                    error=exc,
                    error_key="browser_index_spot_failed",
                    impact="指数行情 akshare+浏览器均失败",
                )
            return snapshot

    if index_df is None or index_df.empty:
        return snapshot

    for key, meta in snapshot.items():
        row = index_df[index_df["代码"] == meta["code"]]
        if row.empty:
            continue
        record = row.iloc[0]
        snapshot[key] = {
            "code": meta["code"],
            "name": meta["name"],
            "price": _safe_float(record.get("最新价"), None),
            "pct": _safe_float(record.get("涨跌幅"), None),
        }
    return snapshot


def collect_index_volume_ratio(symbol: str = "sh000001", recent_days: int = 5, lookback_days: int = 20, context: Optional[ProcessContext] = None) -> Dict[str, Optional[float]]:
    daily = _akshare_call_with_retry(
        ak.stock_zh_index_daily,
        symbol=symbol,
        max_retries=3, base_delay=1.0,
        context=context, error_key="akshare_index_daily",
    )
    if daily is None:
        # akshare 失败时尝试浏览器获取指数历史行情（上证指数用 000001）
        index_code = symbol.replace("sh", "").replace("sz", "")
        if index_code:
            try:
                from agent_runtime.browser_scraper import fetch_stock_history_playwright
                daily = fetch_stock_history_playwright(index_code, days=lookback_days + recent_days + 5)
                if daily is not None and not daily.empty:
                    if context is not None:
                        context.log_error(
                            service="macro_analyst",
                            stage="data_fetch",
                            error=Exception("akshare_index_daily_failed_browser_fallback"),
                            error_key="browser_index_daily_fallback",
                            impact="akshare 指数历史行情获取失败，已降级到浏览器抓取",
                        )
            except Exception as exc:
                if context is not None:
                    context.log_error(
                        service="macro_analyst",
                        stage="data_fetch",
                        error=exc,
                        error_key="browser_index_daily_failed",
                        impact="指数历史行情 akshare+浏览器均失败",
                    )

    if daily is None or daily.empty:
        return {
            "symbol": symbol,
            "recent_avg": None,
            "baseline_avg": None,
            "vol_ratio": None,
        }
    try:
        recent = float(daily["volume"].tail(recent_days).mean())
        baseline = float(daily["volume"].mean())
        return {
            "symbol": symbol,
            "recent_avg": round(recent, 2),
            "baseline_avg": round(baseline, 2),
            "vol_ratio": round(recent / (baseline + 1e-9), 2),
        }
    except (KeyError, ValueError, TypeError):
        return {
            "symbol": symbol,
            "recent_avg": None,
            "baseline_avg": None,
            "vol_ratio": None,
        }


def collect_margin_snapshot(lookback_days: int = 8, context: Optional[ProcessContext] = None) -> Dict[str, Any]:
    checked_dates: set[date] = set()
    for offset in range(1, lookback_days + MARGIN_LOOKBACK_EXTRA):
        anchor = date.today() - timedelta(days=offset)
        trade_day = get_previous_trade_day(anchor)
        if trade_day is None or trade_day in checked_dates:
            continue
        checked_dates.add(trade_day)
        trade_day_str = trade_day.strftime("%Y%m%d")

        sh_df = _akshare_call_with_retry(
            ak.stock_margin_detail_sse,
            date=trade_day_str,
            max_retries=2, base_delay=1.0,
            context=context, error_key="akshare_margin_sse",
        )
        if sh_df is None:
            continue

        if sh_df is None or sh_df.empty:
            continue

        total_margin = 0.0
        sh_cols = [column for column in sh_df.columns if "融资余额" in str(column)]
        if sh_cols:
            total_margin += float(pd.to_numeric(sh_df[sh_cols[0]], errors="coerce").fillna(0).sum())

        sz_df = _akshare_call_with_retry(
            ak.stock_margin_detail_szse,
            date=trade_day_str,
            max_retries=2, base_delay=1.0,
            context=context, error_key="akshare_margin_szse",
        )
        if sz_df is not None:
            try:
                sz_cols = [column for column in sz_df.columns if "融资余额" in str(column)]
                if sz_cols:
                    total_margin += float(pd.to_numeric(sz_df[sz_cols[0]], errors="coerce").fillna(0).sum())
            except (KeyError, ValueError, TypeError):
                pass

        return {
            "trade_date": trade_day.isoformat(),
            "total_margin": round(total_margin / 1e8, 2),
            "unit": "亿元",
        }

    # akshare 全部失败后，尝试浏览器降级获取最近交易日融资融券余额
    try:
        browser_margin = fetch_margin_balance_playwright()
        if browser_margin is not None:
            if context is not None:
                context.log_error(
                    service="macro_analyst",
                    stage="data_fetch",
                    error=Exception("akshare_margin_failed_browser_fallback"),
                    error_key="browser_margin_fallback",
                    impact="akshare 融资融券数据获取失败，已降级到浏览器抓取",
                )
            return browser_margin
    except Exception as exc:
        if context is not None:
            context.log_error(
                service="macro_analyst",
                stage="data_fetch",
                error=exc,
                error_key="browser_margin_failed",
                impact="融资融券 akshare+浏览器均失败",
            )

    return {
        "trade_date": None,
        "total_margin": None,
        "unit": "亿元",
    }


def analyze_macro_environment() -> MacroResult:
    return MacroFilter().analyze()


def macro_result_to_dict(result: MacroResult) -> Dict[str, Any]:
    payload = asdict(result)
    payload["macro_rating"] = _rating_from_alpha(result.alpha)
    return payload


def build_macro_snapshot(context: Optional[ProcessContext] = None) -> Dict[str, Any]:
    import time
    time.sleep(1)  # 频率控制：每次调用间隔至少1秒

    result = analyze_macro_environment()
    payload = macro_result_to_dict(result)
    payload["index_snapshot"] = collect_realtime_index_snapshot(context=context)
    payload["volume_snapshot"] = collect_index_volume_ratio(context=context)
    payload["margin_snapshot"] = collect_margin_snapshot(context=context)

    # 生成关键驱动与风险
    key_drivers = _build_key_drivers(payload)
    key_risks = _build_key_risks(payload)

    # 收集数据缺失标注
    data_gaps: list[Dict[str, str]] = []
    if not payload.get("index_snapshot"):
        data_gaps.append({"field": "index_snapshot", "reason": "指数实时快照缺失", "impact": "无法交叉验证指数收盘值"})
    # 检查 index_snapshot 内部是否全部为空
    idx_snap = payload.get("index_snapshot", {})
    if all(v.get("price") is None for v in idx_snap.values()):
        data_gaps.append({"field": "index_snapshot", "reason": "akshare与浏览器抓取均失败", "impact": "指数快照仅依赖tushare实时报价"})
    if not payload.get("volume_snapshot"):
        data_gaps.append({"field": "volume_snapshot", "reason": "指数量比数据缺失", "impact": "量能判断受限"})
    if not payload.get("margin_snapshot"):
        data_gaps.append({"field": "margin_snapshot", "reason": "融资融券余额数据缺失", "impact": "杠杆情绪判断受限"})

    # 宏观数据缺失
    details = payload.get("details", {})
    if details.get("ppi") is None or (isinstance(details.get("ppi"), float) and str(details.get("ppi")) == "nan"):
        data_gaps.append({"field": "ppi", "reason": "akshare PPI接口返回空或nan", "impact": "国内通胀信号缺失"})
    if details.get("m2_growth") is None or (isinstance(details.get("m2_growth"), float) and str(details.get("m2_growth")) == "nan"):
        data_gaps.append({"field": "m2_growth", "reason": "akshare M2接口返回空或nan", "impact": "货币供应量信号缺失"})

    emotion_cn = _emotion_stage_cn(payload.get("emotion_stage", "冰点"))
    bull_prob = _bull_prob_interval(payload.get("bullish_prob", 0.3))
    neutral_prob = _neutral_prob_interval(payload.get("bullish_prob", 0.3))
    bear_prob = _bear_prob_interval(payload.get("bullish_prob", 0.3))

    if context is not None:
        context.register_stage(
            "macro",
            {"alpha": payload.get("alpha"), "macro_rating": payload.get("macro_rating"), "emotion_stage": emotion_cn, "data_gaps_count": len(data_gaps)},
        )
        # 写入统一格式的产物文件
        import json as _json
        context.write_product(
            f"macro_{context.analysis_date}.json",
            _json.dumps({
                "analysis_date": context.analysis_date,
                "agent": "macro_analyst",
                "stage": "macro",
                "output": {
                    "rating": payload.get("macro_rating", "中性"),
                    "position_coefficient": payload.get("alpha", 0.5),
                    "emotion_stage": emotion_cn,
                    "bull_prob": bull_prob,
                    "neutral_prob": neutral_prob,
                    "bear_prob": bear_prob,
                    "key_drivers": key_drivers,
                    "key_risks": key_risks,
                },
                "data_sources": {
                    "index": {"source": "akshare/sina/tushare", "status": "ok" if details.get("sh_index_realtime") else "missing"},
                    "margin": {"source": "akshare", "status": "ok" if payload.get("margin_snapshot") else "missing"},
                    "volume": {"source": "akshare", "status": "ok" if payload.get("volume_snapshot") else "missing"},
                },
                "data_gaps": data_gaps,
            }, ensure_ascii=False, default=str),
        )
    return payload


def main() -> None:
    print(json.dumps(build_macro_snapshot(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
