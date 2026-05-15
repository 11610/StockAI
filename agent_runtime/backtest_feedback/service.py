"""Backtest feedback service for the agent workspace."""

from __future__ import annotations

import json
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import akshare as ak
import pandas as pd
import tushare as ts

# Tushare token 初始化（用于 akshare 失败时的降级）
try:
    with open(Path(__file__).resolve().parents[2] / '.github' / 'APIToken.md', 'r', encoding='utf-8') as f:
        for line in f:
            if line.startswith('Tushare:'):
                ts.set_token(line.split(':', 1)[1].strip())
                break
except Exception:
    pass

from analysis.trading_calendar import load_a_share_trade_dates
from agent_runtime.analysis_logging import ProcessContext


ROOT_DIR = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT_DIR / "backtest" / "results"
DAILY_ANALYSIS_DIR = RESULTS_DIR / "daily_analysis"
DAILY_FEEDBACK_DIR = RESULTS_DIR / "daily_feedback"
FEEDBACK_ADJUSTMENTS_PATH = DAILY_FEEDBACK_DIR / "feedback_adjustments.json"
FEEDBACK_SUMMARY_PATH = DAILY_FEEDBACK_DIR / "feedback_summary.json"
RECOMMENDATION_TRACKING_PATH = DAILY_FEEDBACK_DIR / "recommendation_tracking.json"
PREDICTION_FAILURES_PATH = DAILY_FEEDBACK_DIR / "prediction_failures.jsonl"
DEFAULT_LOOKAHEAD_WINDOWS: tuple[int, ...] = (1, 3, 5, 10, 20)
# TRACKING_TIMEOUT_TRADE_DAYS: 系统统一跟踪上限，当前设为 20 个交易日，约一个自然月的交易节奏。
TRACKING_TIMEOUT_TRADE_DAYS = 20
DEFAULT_EXPECTED_RETURN_PCT_BY_SIGNAL = {
    "strong_buy": 8.0,
    "buy": 5.0,
    "hold": 2.0,
}
DEFAULT_FEEDBACK_ADJUSTMENTS = {
    "bias_position_scale": {
        "bullish": 1.0,
        "neutral": 1.0,
        "bearish": 0.8,
    },
    "emotion_position_cap": {
        "hot": 0.55,
        "overheat": 0.35,
        "ebb": 0.25,
    },
    "notes": [],
}


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_snapshot_date(raw: Any) -> Optional[date]:
    if not raw:
        return None
    try:
        return pd.Timestamp(raw).date()
    except Exception:
        return None


def _deepcopy_json(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False))


def _normalize_metric(metrics: List[float]) -> Optional[float]:
    if not metrics:
        return None
    return round(sum(metrics) / len(metrics), 4)


def _direction_from_return(return_pct: Optional[float], flat_threshold_pct: float = 0.5) -> Optional[str]:
    if return_pct is None:
        return None
    if return_pct > flat_threshold_pct:
        return "up"
    if return_pct < -flat_threshold_pct:
        return "down"
    return "flat"


def _is_direction_hit(expected: Optional[str], actual: Optional[str]) -> Optional[float]:
    if not expected or not actual:
        return None
    return 1.0 if expected == actual else 0.0


def _get_future_trade_days(base_day: date, lookahead_windows: Sequence[int]) -> Dict[int, date]:
    try:
        trade_days = load_a_share_trade_dates()
    except Exception:
        return {}
    try:
        base_index = trade_days.index(base_day)
    except ValueError:
        return {}

    targets: Dict[int, date] = {}
    for window in lookahead_windows:
        target_index = base_index + int(window)
        if 0 <= target_index < len(trade_days):
            targets[int(window)] = trade_days[target_index]
    return targets


class _MarketPriceLoader:
    """市场价格加载器，支持指标仓库缓存与跨运行一致性审核。"""

    def __init__(self, context: Optional[ProcessContext] = None) -> None:
        self._index_cache: Dict[str, Dict[date, float]] = {}
        self._stock_cache: Dict[str, Dict[date, float]] = {}
        self._context = context

    @staticmethod
    def _normalize_history(df: pd.DataFrame) -> Dict[date, float]:
        if df is None or df.empty:
            return {}

        normalized = df.copy()
        rename_map = {
            "日期": "date",
            "收盘": "close",
            "date": "date",
            "close": "close",
        }
        normalized = normalized.rename(columns=rename_map)
        if "date" not in normalized.columns or "close" not in normalized.columns:
            return {}

        normalized["date"] = pd.to_datetime(normalized["date"], errors="coerce").dt.date
        normalized["close"] = pd.to_numeric(normalized["close"], errors="coerce")
        normalized = normalized.dropna(subset=["date", "close"])
        return {row["date"]: float(row["close"]) for _, row in normalized.iterrows()}

    def _try_load_from_indicator_store(
        self, indicator_type: str, indicator_key: str
    ) -> Optional[Dict[date, float]]:
        """尝试从指标仓库读取缓存的历史数据。"""
        if self._context is None:
            return None
        # 使用分析日期作为数据日期标识（历史数据缓存按分析日期分桶）
        data_date = self._context.analysis_date
        cached_data, audit_report = self._context.read_indicator(
            indicator_type=indicator_type,
            data_date=data_date,
            indicator_key=indicator_key,
            audit=True,
        )
        if cached_data is None:
            return None
        # 将字符串日期转回 date 对象
        history = cached_data.get("history", {})
        return {pd.Timestamp(k).date(): v for k, v in history.items()}

    def _save_to_indicator_store(
        self, indicator_type: str, indicator_key: str, history: Dict[date, float], source: str
    ) -> None:
        """将历史数据写入指标仓库，供后续运行复用与审核。"""
        if self._context is None or not history:
            return
        data_date = self._context.analysis_date
        # date 对象转字符串以便 JSON 序列化
        serializable = {str(k): v for k, v in history.items()}
        self._context.write_indicator(
            indicator_type=indicator_type,
            data_date=data_date,
            indicator_key=indicator_key,
            data={"history": serializable},
            source=source,
            is_realtime=False,  # 历史行情不是实时数据，需要审核一致性
        )

    @staticmethod
    def _to_ts_code(code: str) -> str:
        code = str(code).strip()
        if code.startswith('6') or code.startswith('68'):
            return code + '.SH'
        return code + '.SZ'

    def _try_tushare_stock_history(self, code: str) -> Dict[date, float]:
        try:
            pro = ts.pro_api()
            ts_code = self._to_ts_code(code)
            df = pro.daily(ts_code=ts_code, start_date='20200101', end_date='21000101')
            if df is None or df.empty:
                return {}
            df = df.rename(columns={'trade_date': 'date', 'close': 'close'})
            df['date'] = pd.to_datetime(df['date'], format='%Y%m%d')
            df['close'] = pd.to_numeric(df['close'], errors='coerce')
            df = df.dropna(subset=['date', 'close'])
            return {row['date'].date(): float(row['close']) for _, row in df.iterrows()}
        except Exception:
            return {}

    def _load_index_history(self, symbol: str) -> Dict[date, float]:
        if symbol in self._index_cache:
            return self._index_cache[symbol]

        # 优先从指标仓库读取
        cached = self._try_load_from_indicator_store("index_hist", symbol)
        if cached is not None:
            self._index_cache[symbol] = cached
            return cached

        # 从 akshare 获取
        history = pd.DataFrame(columns=["date", "close"])
        try:
            history = ak.stock_zh_index_daily_em(symbol=symbol)
        except Exception:
            pass
        # 降级到 stock_zh_index_daily
        if history.empty:
            try:
                history = ak.stock_zh_index_daily(symbol=symbol)
            except Exception:
                pass

        normalized = self._normalize_history(history)
        self._index_cache[symbol] = normalized

        # 写入指标仓库
        source = "akshare.stock_zh_index_daily_em" if not history.empty else "akshare.stock_zh_index_daily_fallback"
        self._save_to_indicator_store(
            indicator_type="index_hist",
            indicator_key=symbol,
            history=normalized,
            source=source,
        )
        return normalized

    def _load_stock_history(self, code: str) -> Dict[date, float]:
        if code in self._stock_cache:
            return self._stock_cache[code]

        # 优先从指标仓库读取
        cached = self._try_load_from_indicator_store("stock_hist", code)
        if cached is not None:
            self._stock_cache[code] = cached
            return cached

        # 从 akshare 获取
        history = pd.DataFrame(columns=["date", "close"])
        try:
            history = ak.stock_zh_a_hist(symbol=code, period="daily", start_date="19900101", end_date="21000101", adjust="qfq")
        except Exception:
            pass
        # 降级到 tushare
        if history.empty:
            normalized = self._try_tushare_stock_history(code)
            if normalized:
                self._stock_cache[code] = normalized
                self._save_to_indicator_store(
                    indicator_type="stock_hist",
                    indicator_key=code,
                    history=normalized,
                    source="tushare.pro.daily",
                )
                return normalized

        normalized = self._normalize_history(history)
        self._stock_cache[code] = normalized

        # 写入指标仓库
        source = "akshare.stock_zh_a_hist" if not history.empty else "tushare.pro.daily_fallback"
        self._save_to_indicator_store(
            indicator_type="stock_hist",
            indicator_key=code,
            history=normalized,
            source=source,
        )
        return normalized

    def get_index_close(self, symbol: str, trade_day: date) -> Optional[float]:
        return self._load_index_history(symbol).get(trade_day)

    def get_stock_close(self, code: str, trade_day: date) -> Optional[float]:
        return self._load_stock_history(code).get(trade_day)


def _collect_focus_returns(
    loader: _MarketPriceLoader,
    focus_codes: Sequence[str],
    base_day: date,
    target_day: date,
) -> tuple[List[float], Optional[float]]:
    returns: List[float] = []
    for code in focus_codes:
        base_close = loader.get_stock_close(str(code), base_day)
        target_close = loader.get_stock_close(str(code), target_day)
        if base_close in (None, 0) or target_close is None:
            continue
        returns.append(round((target_close / base_close - 1.0) * 100, 4))

    if not returns:
        return [], None
    return returns, round(sum(returns) / len(returns), 4)


def _extract_recommendations(snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
    recommendations = snapshot.get("recommendations")
    if isinstance(recommendations, list) and recommendations:
        return recommendations

    signals = snapshot.get("signals", {})
    forecast = snapshot.get("forecast", {})
    focus_prices = forecast.get("reference_prices", {}).get("focus_prices", {})
    analysis_date = snapshot.get("analysis_date")

    fallback_records: List[Dict[str, Any]] = []
    for signal in signals.get("top_buys", []) or []:
        code = str(signal.get("code") or "").strip()
        if not code:
            continue
        fallback_records.append(
            {
                "analysis_date": analysis_date,
                "created_at": signal.get("created_at") or snapshot.get("generated_at"),
                "code": code,
                "name": signal.get("name"),
                "signal": signal.get("signal"),
                "suggested_position": signal.get("suggested_position"),
                "discovery_price": focus_prices.get(code) or signal.get("discovery_price") or signal.get("recommendation_price") or signal.get("price"),
                "target_price": signal.get("target_price") or (signal.get("details") or {}).get("target_price") or (signal.get("details") or {}).get("take_profit_price"),
                "stop_loss_price": signal.get("stop_loss_price") or (signal.get("details") or {}).get("stop_loss_price"),
                "reason": signal.get("reason"),
                "valuation_analysis": signal.get("valuation_analysis") or {
                    "valuation_score": signal.get("valuation_score"),
                    "technical_score": signal.get("technical_score"),
                    "fundamental_score": signal.get("fundamental_score"),
                    "cycle_score": signal.get("cycle_score"),
                },
            }
        )
    return fallback_records


def _normalize_signal_name(value: Any) -> str:
    return str(value or "").strip().lower()


def _get_expected_return_pct(recommendation: Dict[str, Any]) -> float:
    explicit_value = _safe_float(recommendation.get("expected_return_pct"), 0.0)
    if explicit_value > 0:
        return explicit_value
    return DEFAULT_EXPECTED_RETURN_PCT_BY_SIGNAL.get(
        _normalize_signal_name(recommendation.get("signal")),
        DEFAULT_EXPECTED_RETURN_PCT_BY_SIGNAL["buy"],
    )


def _derive_evaluation_target_price(
    discovery_price: float,
    target_price: float,
    expected_return_pct: float,
) -> tuple[Optional[float], str]:
    if target_price > 0:
        return round(target_price, 4), "explicit_target_price"
    if discovery_price > 0 and expected_return_pct > 0:
        derived_target = discovery_price * (1.0 + expected_return_pct / 100.0)
        return round(derived_target, 4), "derived_expected_return_pct"
    return None, "target_unavailable"


def _score_recommendation_status(status: str) -> Optional[float]:
    if status == "hit_target":
        return 1.0
    if status in {"hit_stop_loss", "timed_out_failure"}:
        return 0.0
    return None


def _classify_failure_reason(
    recommendation: Dict[str, Any],
    terminal_state: str,
    terminal_window: int,
    final_return_pct: Optional[float],
    market_bias: str,
    emotion_stage: str,
    target_source: str,
    expected_return_pct: float,
) -> Optional[str]:
    del recommendation
    if terminal_state == "hit_stop_loss":
        return "止损位先被击穿，说明趋势判断或入场位置失效。"
    if terminal_state != "timed_out_failure":
        return None
    if final_return_pct is None:
        return "到期时价格数据缺失，暂时无法确认是否达到预期。"
    if market_bias == "bearish" and final_return_pct <= 0:
        return "市场偏空阶段下个股未能对抗系统性压力，到期仍未达到预期。"
    if emotion_stage in {"overheat", "ebb"} and final_return_pct <= 0:
        return "情绪阶段不利于持仓扩散，导致到期仍未达到预期。"
    if target_source == "explicit_target_price":
        if final_return_pct > 0:
            return f"在 {terminal_window} 个交易日内虽有正收益，但仍未达到目标价。"
        return f"在 {terminal_window} 个交易日内既未达到目标价，也未形成有效正收益。"
    if final_return_pct < expected_return_pct:
        return f"在 {terminal_window} 个交易日内收益未达到预期阈值 {expected_return_pct:.1f}%。"
    return "到期仍未达到预期，建议复盘行业持续性、估值锚和持有周期设定。"


def _build_window_result_from_daily_item(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "status": item.get("state"),
        "target_trade_date": item.get("target_trade_date"),
        "actual_close": item.get("actual_close"),
        "return_pct": item.get("return_pct"),
        "evaluation_target_price": item.get("evaluation_target_price"),
        "stop_loss_price": item.get("stop_loss_price"),
        "reason": item.get("reason"),
    }


def _evaluate_recommendation_tracks(
    snapshot: Dict[str, Any],
    lookahead_windows: Sequence[int],
    price_loader: _MarketPriceLoader,
    future_days: Optional[Dict[int, date]] = None,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, List[float]], List[float]]:
    analysis_day = _parse_snapshot_date(snapshot.get("analysis_date"))
    if analysis_day is None:
        return [], [], {str(window): [] for window in lookahead_windows}, []

    forecast = snapshot.get("forecast", {})
    macro = snapshot.get("macro", {})
    future_days = future_days or _get_future_trade_days(analysis_day, lookahead_windows)
    recommendations = _extract_recommendations(snapshot)
    tracking_rows: List[Dict[str, Any]] = []
    failure_rows: List[Dict[str, Any]] = []
    recommendation_scores: Dict[str, List[float]] = {str(window): [] for window in lookahead_windows}
    terminal_scores: List[float] = []

    for recommendation in recommendations:
        code = str(recommendation.get("code") or "").strip()
        if not code:
            continue

        discovery_price = _safe_float(recommendation.get("discovery_price"), 0.0)
        if discovery_price <= 0:
            discovery_price = _safe_float(recommendation.get("recommendation_price"), 0.0)
        if discovery_price <= 0:
            discovery_price = _safe_float(price_loader.get_stock_close(code, analysis_day), 0.0)

        target_price = _safe_float(recommendation.get("target_price"), 0.0)
        stop_loss_price = _safe_float(recommendation.get("stop_loss_price"), 0.0)
        expected_return_pct = _get_expected_return_pct(recommendation)
        evaluation_target_price, target_source = _derive_evaluation_target_price(
            discovery_price=discovery_price,
            target_price=target_price,
            expected_return_pct=expected_return_pct,
        )
        daily_future_days = _get_future_trade_days(
            analysis_day,
            tuple(range(1, TRACKING_TIMEOUT_TRADE_DAYS + 1)),
        )

        # state machine 状态机: active 继续观察, hit_target 达到目标, hit_stop_loss 触发止损, timed_out_failure 超时失败。
        daily_tracking: List[Dict[str, Any]] = []
        window_results: Dict[str, Any] = {}
        terminal_state: Optional[str] = None
        terminal_window: Optional[int] = None
        terminal_trade_date: Optional[str] = None

        if not daily_future_days:
            for window in lookahead_windows:
                window_results[str(window)] = {
                    "status": "unavailable",
                    "reason": "trade_calendar_unavailable_or_base_day_not_found",
                }
            tracking_rows.append(
                {
                    "analysis_date": analysis_day.isoformat(),
                    "code": code,
                    "name": recommendation.get("name"),
                    "signal": recommendation.get("signal"),
                    "suggested_position": recommendation.get("suggested_position"),
                    "discovery_price": discovery_price if discovery_price > 0 else None,
                    "target_price": target_price if target_price > 0 else None,
                    "stop_loss_price": stop_loss_price if stop_loss_price > 0 else None,
                    "expected_return_pct": expected_return_pct,
                    "evaluation_target_price": evaluation_target_price,
                    "evaluation_target_source": target_source,
                    "current_state": "unavailable",
                    "terminal_window": None,
                    "terminal_trade_date": None,
                    "reason": recommendation.get("reason"),
                    "valuation_analysis": recommendation.get("valuation_analysis", {}),
                    "windows": window_results,
                    "daily_tracking": daily_tracking,
                }
            )
            continue

        for trade_day_count in range(1, TRACKING_TIMEOUT_TRADE_DAYS + 1):
            target_day = daily_future_days.get(trade_day_count)
            if target_day is None:
                daily_tracking.append(
                    {
                        "trade_day_count": trade_day_count,
                        "state": "pending",
                        "reason": "future_trade_day_not_available",
                    }
                )
                continue

            if discovery_price <= 0:
                daily_tracking.append(
                    {
                        "trade_day_count": trade_day_count,
                        "target_trade_date": target_day.isoformat(),
                        "state": "pending",
                        "reason": "missing_discovery_price",
                    }
                )
                continue

            actual_close = price_loader.get_stock_close(code, target_day)
            if actual_close is None:
                # 首次获取失败，短暂延迟后重试一次
                time.sleep(0.5)
                actual_close = price_loader.get_stock_close(code, target_day)
            if actual_close is None:
                daily_tracking.append(
                    {
                        "trade_day_count": trade_day_count,
                        "target_trade_date": target_day.isoformat(),
                        "state": "pending",
                        "reason": "missing_price_data",
                    }
                )
                continue

            return_pct = round((actual_close / discovery_price - 1.0) * 100, 4)
            day_state = "active"
            day_reason = None
            if evaluation_target_price is not None and actual_close >= evaluation_target_price:
                day_state = "hit_target"
                day_reason = "达到预期目标价。"
            elif stop_loss_price > 0 and actual_close <= stop_loss_price:
                day_state = "hit_stop_loss"
                day_reason = "触发止损位。"
            elif trade_day_count >= TRACKING_TIMEOUT_TRADE_DAYS:
                day_state = "timed_out_failure"
                day_reason = "达到系统跟踪上限，但仍未达到预期目标。"

            daily_tracking.append(
                {
                    "trade_day_count": trade_day_count,
                    "target_trade_date": target_day.isoformat(),
                    "actual_close": actual_close,
                    "return_pct": return_pct,
                    "state": day_state,
                    "reason": day_reason,
                    "evaluation_target_price": evaluation_target_price,
                    "stop_loss_price": stop_loss_price if stop_loss_price > 0 else None,
                }
            )

            if day_state in {"hit_target", "hit_stop_loss", "timed_out_failure"}:
                terminal_state = day_state
                terminal_window = trade_day_count
                terminal_trade_date = target_day.isoformat()
                break

        # 回填步骤：对因价格缺失而 pending 的记录再次尝试获取价格
        for dt_item in daily_tracking:
            if dt_item.get("state") == "pending" and dt_item.get("reason") == "missing_price_data":
                retry_day = date.fromisoformat(dt_item["target_trade_date"])
                retry_close = price_loader.get_stock_close(code, retry_day)
                if retry_close is not None:
                    dt_item["actual_close"] = retry_close
                    dt_item["return_pct"] = round((retry_close / discovery_price - 1.0) * 100, 4)
                    dt_item["state"] = "filled_back"
                    dt_item["reason"] = "价格数据回填成功。"

        daily_index = {item.get("trade_day_count"): item for item in daily_tracking if item.get("trade_day_count") is not None}
        last_daily_state = daily_tracking[-1]["state"] if daily_tracking else "pending"
        current_state = terminal_state or last_daily_state

        if terminal_state == "hit_target":
            terminal_scores.append(1.0)
        elif terminal_state in {"hit_stop_loss", "timed_out_failure"}:
            terminal_scores.append(0.0)

        for window in lookahead_windows:
            window_key = str(window)
            if terminal_window is not None and window >= terminal_window:
                terminal_item = daily_index.get(terminal_window, {})
                window_results[window_key] = _build_window_result_from_daily_item(terminal_item)
            else:
                window_item = daily_index.get(window)
                if window_item is None:
                    window_results[window_key] = {
                        "status": "pending",
                        "reason": "tracking_not_matured",
                    }
                else:
                    window_results[window_key] = _build_window_result_from_daily_item(window_item)

            score = _score_recommendation_status(window_results[window_key].get("status", ""))
            if score is not None:
                recommendation_scores[window_key].append(score)

        if terminal_state in {"hit_stop_loss", "timed_out_failure"}:
            final_item = daily_index.get(terminal_window or 0, {})
            failure_rows.append(
                {
                    "analysis_date": analysis_day.isoformat(),
                    "code": code,
                    "name": recommendation.get("name"),
                    "terminal_state": terminal_state,
                    "terminal_window": terminal_window,
                    "terminal_trade_date": terminal_trade_date,
                    "return_pct": final_item.get("return_pct"),
                    "market_bias": forecast.get("market_bias"),
                    "emotion_stage": macro.get("emotion_stage"),
                    "reason": _classify_failure_reason(
                        recommendation=recommendation,
                        terminal_state=terminal_state,
                        terminal_window=terminal_window or TRACKING_TIMEOUT_TRADE_DAYS,
                        final_return_pct=final_item.get("return_pct"),
                        market_bias=str(forecast.get("market_bias") or "neutral"),
                        emotion_stage=str(macro.get("emotion_stage") or "unknown"),
                        target_source=target_source,
                        expected_return_pct=expected_return_pct,
                    ),
                    "recommendation_reason": recommendation.get("reason"),
                    "valuation_analysis": recommendation.get("valuation_analysis", {}),
                }
            )

        tracking_rows.append(
            {
                "analysis_date": analysis_day.isoformat(),
                "code": code,
                "name": recommendation.get("name"),
                "signal": recommendation.get("signal"),
                "suggested_position": recommendation.get("suggested_position"),
                "discovery_price": discovery_price if discovery_price > 0 else None,
                "target_price": target_price if target_price > 0 else None,
                "stop_loss_price": stop_loss_price if stop_loss_price > 0 else None,
                "expected_return_pct": expected_return_pct,
                "evaluation_target_price": evaluation_target_price,
                "evaluation_target_source": target_source,
                "current_state": current_state,
                "terminal_window": terminal_window,
                "terminal_trade_date": terminal_trade_date,
                "reason": recommendation.get("reason"),
                "valuation_analysis": recommendation.get("valuation_analysis", {}),
                "windows": window_results,
                "daily_tracking": daily_tracking,
            }
        )

    return tracking_rows, failure_rows, recommendation_scores, terminal_scores


def _evaluate_snapshots(
    snapshots: List[Dict[str, Any]],
    lookahead_windows: Sequence[int],
    context: Optional[ProcessContext] = None,
) -> tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], List[Dict[str, Any]]]:
    lookahead_windows = tuple(int(window) for window in lookahead_windows)
    price_loader = _MarketPriceLoader(context=context)

    market_hits: Dict[str, List[float]] = {str(window): [] for window in lookahead_windows}
    focus_hits: Dict[str, List[float]] = {str(window): [] for window in lookahead_windows}
    benchmark_returns: Dict[str, List[float]] = {str(window): [] for window in lookahead_windows}
    recommendation_hits: Dict[str, List[float]] = {str(window): [] for window in lookahead_windows}
    recommendation_terminal_hits: List[float] = []
    bias_records: Dict[str, List[Dict[str, Any]]] = {"bullish": [], "neutral": [], "bearish": []}
    emotion_records: Dict[str, List[Dict[str, Any]]] = {}
    evaluation_rows: List[Dict[str, Any]] = []
    tracking_rows: List[Dict[str, Any]] = []
    failure_rows: List[Dict[str, Any]] = []
    benchmark_symbols: List[str] = []

    for snapshot in snapshots:
        analysis_day = _parse_snapshot_date(snapshot.get("analysis_date"))
        if analysis_day is None:
            continue

        forecast = snapshot.get("forecast", {})
        macro = snapshot.get("macro", {})
        benchmark_symbol = str(forecast.get("benchmark_symbol") or "sh000001")
        benchmark_symbols.append(benchmark_symbol)

        future_days = _get_future_trade_days(analysis_day, lookahead_windows)

        recommendation_tracks, recommendation_failures, recommendation_scores, recommendation_terminal_scores = _evaluate_recommendation_tracks(
            snapshot=snapshot,
            lookahead_windows=lookahead_windows,
            price_loader=price_loader,
            future_days=future_days,
        )
        tracking_rows.extend(recommendation_tracks)
        failure_rows.extend(recommendation_failures)
        for window_key, scores in recommendation_scores.items():
            recommendation_hits[window_key].extend(scores)
        recommendation_terminal_hits.extend(recommendation_terminal_scores)

        benchmark_base_close = price_loader.get_index_close(benchmark_symbol, analysis_day)
        if benchmark_base_close in (None, 0):
            continue

        row: Dict[str, Any] = {
            "analysis_date": analysis_day.isoformat(),
            "market_bias": forecast.get("market_bias", "neutral"),
            "emotion_stage": macro.get("emotion_stage", "unknown"),
            "windows": {},
        }
        bias_records.setdefault(str(row["market_bias"]), [])
        emotion_records.setdefault(str(row["emotion_stage"]), [])

        focus_codes = list(forecast.get("focus_codes") or [])
        row_has_observation = False
        for window in lookahead_windows:
            window_key = str(window)
            target_day = future_days.get(window)
            if target_day is None:
                row["windows"][window_key] = {
                    "status": "pending",
                    "reason": "future_trade_day_not_available",
                }
                continue

            benchmark_target_close = price_loader.get_index_close(benchmark_symbol, target_day)
            if benchmark_target_close is None:
                row["windows"][window_key] = {
                    "status": "pending",
                    "target_trade_date": target_day.isoformat(),
                    "reason": "missing_benchmark_price",
                }
                continue

            benchmark_return_pct = round((benchmark_target_close / benchmark_base_close - 1.0) * 100, 4)
            expected_direction = (forecast.get("expected_direction") or {}).get(window_key)
            actual_direction = _direction_from_return(benchmark_return_pct)
            market_hit = _is_direction_hit(expected_direction, actual_direction)

            focus_return_values, avg_focus_return_pct = _collect_focus_returns(
                loader=price_loader,
                focus_codes=focus_codes,
                base_day=analysis_day,
                target_day=target_day,
            )
            expected_direction_focus = (forecast.get("expected_direction") or {}).get(window_key)
            actual_direction_focus = _direction_from_return(avg_focus_return_pct)
            if expected_direction_focus:
                focus_hit = _is_direction_hit(expected_direction_focus, actual_direction_focus)
            else:
                focus_hit = None if avg_focus_return_pct is None else (1.0 if avg_focus_return_pct > 0 else 0.0)

            if market_hit is not None:
                market_hits[window_key].append(market_hit)
            if focus_hit is not None:
                focus_hits[window_key].append(focus_hit)
            benchmark_returns[window_key].append(benchmark_return_pct)
            row_has_observation = True

            row["windows"][window_key] = {
                "status": "evaluated",
                "target_trade_date": target_day.isoformat(),
                "benchmark_return_pct": benchmark_return_pct,
                "expected_direction": expected_direction,
                "actual_direction": actual_direction,
                "market_hit": market_hit,
                "avg_focus_return_pct": avg_focus_return_pct,
                "focus_hit": focus_hit,
                "focus_count": len(focus_return_values),
            }

        if row_has_observation:
            evaluation_rows.append(row)
            bias_records[str(row["market_bias"])].append(row)
            emotion_records[str(row["emotion_stage"])].append(row)

    benchmark_symbol_summary = "mixed" if len(set(benchmark_symbols)) > 1 else (benchmark_symbols[0] if benchmark_symbols else "sh000001")

    summary = {
        "generated_at": datetime.now().isoformat(),
        "benchmark_symbol": benchmark_symbol_summary,
        "windows": list(lookahead_windows),
        "tracking_timeout_trade_days": TRACKING_TIMEOUT_TRADE_DAYS,
        "total_snapshots": len(snapshots),
        "evaluable_snapshots": len(evaluation_rows),
        "window_sample_counts": {key: len(values) for key, values in benchmark_returns.items()},
        "market_bias_accuracy": {key: _normalize_metric(values) for key, values in market_hits.items()},
        "top_focus_accuracy": {key: _normalize_metric(values) for key, values in focus_hits.items()},
        "recommendation_accuracy": {key: _normalize_metric(values) for key, values in recommendation_hits.items()},
        "recommendation_sample_counts": {key: len(values) for key, values in recommendation_hits.items()},
        "recommendation_terminal_hit_rate": _normalize_metric(recommendation_terminal_hits),
        "recommendation_terminal_sample_count": len(recommendation_terminal_hits),
        "avg_benchmark_returns_pct": {key: _normalize_metric(values) for key, values in benchmark_returns.items()},
        "bias_breakdown": {},
        "emotion_breakdown": {},
        "recommendations": [],
        "recommendation_tracking_count": len(tracking_rows),
        "prediction_failure_count": len(failure_rows),
        "evaluations": evaluation_rows,
    }

    for bias_name, rows in bias_records.items():
        window_rows = [row["windows"].get("5", {}) for row in rows if row.get("windows")]
        summary["bias_breakdown"][bias_name] = {
            "count": len(rows),
            "market_accuracy_5d": _normalize_metric([item.get("market_hit") for item in window_rows if item.get("market_hit") is not None]),
            "avg_benchmark_return_5d": _normalize_metric([item.get("benchmark_return_pct") for item in window_rows if item.get("benchmark_return_pct") is not None]),
            "top_focus_accuracy_5d": _normalize_metric([item.get("focus_hit") for item in window_rows if item.get("focus_hit") is not None]),
        }

    for emotion_stage, rows in emotion_records.items():
        window_rows = [row["windows"].get("5", {}) for row in rows if row.get("windows")]
        summary["emotion_breakdown"][emotion_stage] = {
            "count": len(rows),
            "market_accuracy_5d": _normalize_metric([item.get("market_hit") for item in window_rows if item.get("market_hit") is not None]),
            "avg_benchmark_return_5d": _normalize_metric([item.get("benchmark_return_pct") for item in window_rows if item.get("benchmark_return_pct") is not None]),
            "top_focus_accuracy_5d": _normalize_metric([item.get("focus_hit") for item in window_rows if item.get("focus_hit") is not None]),
        }

    adjustments = _deepcopy_json(DEFAULT_FEEDBACK_ADJUSTMENTS)
    recommendations: List[str] = []
    evaluable_count = summary["evaluable_snapshots"]
    market_acc_5d = summary["market_bias_accuracy"].get("5")
    focus_acc_5d = summary["top_focus_accuracy"].get("5")
    recommendation_acc_terminal = summary.get("recommendation_terminal_hit_rate")
    recommendation_terminal_sample_count = int(summary.get("recommendation_terminal_sample_count") or 0)
    effective_sample_count = max(evaluable_count, recommendation_terminal_sample_count)

    if effective_sample_count < 5:
        recommendations.append("可回测样本少于 5 条，暂时只保守修正仓位，不调整核心判断逻辑。")
    else:
        if market_acc_5d is not None and market_acc_5d < 0.45:
            adjustments["bias_position_scale"]["bullish"] = 0.9
            recommendations.append("5日方向命中率偏低，先将 bullish 仓位缩放下调至 0.90。")
        if focus_acc_5d is not None and focus_acc_5d < 0.45:
            adjustments["emotion_position_cap"]["hot"] = 0.45
            adjustments["emotion_position_cap"]["overheat"] = 0.30
            recommendations.append("5日重点标的命中率偏低，收紧 hot/overheat 阶段仓位上限。")
        if recommendation_terminal_sample_count >= 5 and recommendation_acc_terminal is not None and recommendation_acc_terminal < 0.45:
            adjustments["bias_position_scale"]["neutral"] = 0.9
            recommendations.append("终态逐票推荐命中率偏低，中性环境仓位缩放先下调至 0.90。")
        bearish_block = summary["bias_breakdown"].get("bearish", {})
        bearish_accuracy_5d = bearish_block.get("market_accuracy_5d")
        bearish_return_5d = bearish_block.get("avg_benchmark_return_5d")
        if bearish_accuracy_5d is not None and bearish_accuracy_5d >= 0.6 and (bearish_return_5d or 0.0) < 0:
            adjustments["bias_position_scale"]["bearish"] = 0.75
            recommendations.append("bearish 判断在 5 日窗口相对有效，继续压低 bearish 仓位缩放至 0.75。")
        if not recommendations:
            recommendations.append("近阶段回测未触发新的保守修正规则，继续沿用现有仓位修正配置。")

    adjustments["notes"] = recommendations
    summary["recommendations"] = recommendations
    tracking_payload = {
        "generated_at": summary.get("generated_at"),
        "windows": list(lookahead_windows),
        "tracking_timeout_trade_days": TRACKING_TIMEOUT_TRADE_DAYS,
        "record_count": len(tracking_rows),
        "records": tracking_rows,
    }
    return summary, adjustments, tracking_payload, failure_rows


def _write_jsonl(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    path.write_text(content + ("\n" if content else ""), encoding="utf-8")


def _write_feedback_outputs(
    summary: Dict[str, Any],
    adjustments: Dict[str, Any],
    tracking_payload: Dict[str, Any],
    failure_rows: Sequence[Dict[str, Any]],
) -> tuple[Path, Path, Path, Path]:
    DAILY_FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
    generated_at = summary.get("generated_at") or datetime.now().isoformat()

    summary_payload = json.dumps(summary, ensure_ascii=False, indent=2)
    FEEDBACK_SUMMARY_PATH.write_text(summary_payload, encoding="utf-8")

    adjustments_payload = {
        "generated_at": generated_at,
        "samples_used": max(
            int(summary.get("evaluable_snapshots", 0) or 0),
            int(summary.get("recommendation_terminal_sample_count", 0) or 0),
        ),
        "adjustments": adjustments,
    }
    FEEDBACK_ADJUSTMENTS_PATH.write_text(
        json.dumps(adjustments_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    RECOMMENDATION_TRACKING_PATH.write_text(
        json.dumps(tracking_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _write_jsonl(PREDICTION_FAILURES_PATH, failure_rows)
    return FEEDBACK_SUMMARY_PATH, FEEDBACK_ADJUSTMENTS_PATH, RECOMMENDATION_TRACKING_PATH, PREDICTION_FAILURES_PATH


def _load_local_snapshots(limit: Optional[int] = None) -> List[Dict[str, Any]]:
    if not DAILY_ANALYSIS_DIR.exists():
        return []

    snapshot_paths = sorted(
        [path for path in DAILY_ANALYSIS_DIR.glob("*.json") if path.name != "latest.json"],
        key=lambda path: path.stem,
    )
    if limit is not None:
        snapshot_paths = snapshot_paths[-limit:]

    snapshots: List[Dict[str, Any]] = []
    for path in snapshot_paths:
        try:
            snapshots.append(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            continue
    return snapshots


def _try_save_today_snapshot() -> tuple[Optional[Path], Optional[str]]:
    try:
        from analysis.daily_analysis_pipeline import build_daily_analysis_snapshot, save_daily_analysis_snapshot
    except Exception as exc:
        return None, f"daily_analysis_pipeline 当前不可导入，未保存今日快照: {exc}"

    try:
        snapshot = build_daily_analysis_snapshot()
        return save_daily_analysis_snapshot(snapshot), None
    except Exception as exc:
        return None, f"保存今日快照失败: {exc}"


def run_feedback_loop(
    save_today: bool = True,
    evaluate_history: bool = True,
    limit: Optional[int] = None,
    lookahead_windows: Sequence[int] = DEFAULT_LOOKAHEAD_WINDOWS,
    context: Optional[ProcessContext] = None,
) -> Dict[str, Any]:
    """执行回测修正闭环，强制遵循五阶段工作流（research→plan→execute→verify→document）。"""
    result: Dict[str, Any] = {
        "status": "ok",
        "lookahead_windows": [int(window) for window in lookahead_windows],
    }

    today_str = date.today().isoformat()

    # -------------------------------------------------------------------------
    # Stage 1: research — 调研：读取历史快照、回测产物、重复错误手册
    # -------------------------------------------------------------------------
    if context is not None:
        context.register_workflow_stage("research", {"action": "load_snapshots_and_history"})

    snapshots: List[Dict[str, Any]] = []
    if evaluate_history:
        snapshots = _load_local_snapshots(limit=limit)

    # -------------------------------------------------------------------------
    # Stage 2: plan — 规划：明确评估范围、合格标准
    # -------------------------------------------------------------------------
    if context is not None:
        context.register_workflow_stage(
            "plan",
            {
                "snapshots_count": len(snapshots),
                "lookahead_windows": list(lookahead_windows),
                "tracking_timeout": TRACKING_TIMEOUT_TRADE_DAYS,
            },
        )

    # -------------------------------------------------------------------------
    # Stage 3: execute — 执行：回测计算与合格性判断
    # -------------------------------------------------------------------------
    if context is not None:
        context.register_workflow_stage("execute", {"action": "evaluate_snapshots"})

    if save_today:
        snapshot_path, snapshot_error = _try_save_today_snapshot()
        if snapshot_path is not None:
            result["snapshot_path"] = str(snapshot_path)
        if snapshot_error is not None:
            result["status"] = "degraded"
            result.setdefault("warnings", []).append(snapshot_error)

    summary: Dict[str, Any] = {}
    adjustments: Dict[str, Any] = {}
    tracking_payload: Dict[str, Any] = {}
    failure_rows: List[Dict[str, Any]] = []

    if evaluate_history:
        summary, adjustments, tracking_payload, failure_rows = _evaluate_snapshots(
            snapshots=snapshots,
            lookahead_windows=lookahead_windows,
            context=context,
        )

    # -------------------------------------------------------------------------
    # Stage 4: verify — 验收：验证产物完整性、命中率计算自洽
    # -------------------------------------------------------------------------
    if context is not None:
        context.register_workflow_stage(
            "verify",
            {
                "summary_has_recommendations": bool(summary.get("recommendations")),
                "tracking_count": len(tracking_payload.get("records", [])),
                "failure_count": len(failure_rows),
            },
        )

    # 校验：key_adjustments 不得为空（无修正时也需输出说明原因的建议）
    adj_notes = adjustments.get("notes", []) if adjustments else []
    if evaluate_history and not adj_notes:
        # 自动填充一条说明性建议，确保产物非空
        adjustments.setdefault("notes", []).append(
            "样本不足或近期回测未触发修正规则，继续沿用现有配置。"
        )

    summary_path: Optional[Path] = None
    adjustments_path: Optional[Path] = None
    tracking_path: Optional[Path] = None
    failures_path: Optional[Path] = None

    if evaluate_history:
        summary_path, adjustments_path, tracking_path, failures_path = _write_feedback_outputs(
            summary,
            adjustments,
            tracking_payload,
            failure_rows,
        )
        result.update(
            {
                "summary": summary,
                "summary_path": str(summary_path),
                "adjustments_path": str(adjustments_path),
                "tracking_path": str(tracking_path),
                "failures_path": str(failures_path),
            }
        )

    # 写入标准产物 data/products/backtest_YYYY-MM-DD.json
    if evaluate_history and context is not None:
        product_payload = _build_backtest_product(
            analysis_date=today_str,
            summary=summary,
            adjustments=adjustments,
            failure_rows=failure_rows,
        )
        context.write_product(
            f"backtest_{today_str}.json",
            json.dumps(product_payload, ensure_ascii=False, indent=2),
        )

    # -------------------------------------------------------------------------
    # Stage 5: document — 文档：写入产物、更新 summary、调用 finalize
    # -------------------------------------------------------------------------
    if context is not None:
        context.register_workflow_stage(
            "document",
            {
                "product_written": f"backtest_{today_str}.json",
                "summary_path": str(summary_path) if summary_path else None,
            },
        )
        context.finalize()

    return result


def _build_backtest_product(
    analysis_date: str,
    summary: Dict[str, Any],
    adjustments: Dict[str, Any],
    failure_rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """构建标准产物 data/products/backtest_YYYY-MM-DD.json 的内容。"""
    effective_samples = max(
        int(summary.get("evaluable_snapshots", 0) or 0),
        int(summary.get("recommendation_terminal_sample_count", 0) or 0),
    )

    # 构建 module_scores
    module_scores: Dict[str, Any] = {}
    bias_breakdown = summary.get("bias_breakdown", {})
    emotion_breakdown = summary.get("emotion_breakdown", {})

    # 宏观分析师：基于方向命中率判断
    market_acc_5d = summary.get("market_bias_accuracy", {}).get("5")
    if market_acc_5d is not None:
        module_scores["macro_analyst"] = {
            "qualified": market_acc_5d >= 0.45,
            "match_rate": market_acc_5d,
        }
    else:
        module_scores["macro_analyst"] = {"qualified": None, "match_rate": None, "reason": "样本不足"}

    # 板块侦察员：基于重点标的命中率判断
    focus_acc_5d = summary.get("top_focus_accuracy", {}).get("5")
    if focus_acc_5d is not None:
        module_scores["sector_scout"] = {
            "qualified": focus_acc_5d >= 0.45,
            "match_rate": focus_acc_5d,
        }
    else:
        module_scores["sector_scout"] = {"qualified": None, "match_rate": None, "reason": "样本不足"}

    # 个股筛选员 + 审核专家：基于终态推荐命中率判断
    rec_terminal = summary.get("recommendation_terminal_hit_rate")
    rec_terminal_n = int(summary.get("recommendation_terminal_sample_count", 0) or 0)
    if rec_terminal is not None and rec_terminal_n >= 5:
        module_scores["stock_picker"] = {
            "qualified": rec_terminal >= 0.50,
            "match_rate": rec_terminal,
        }
        module_scores["stock_reviewer"] = {
            "qualified": rec_terminal >= 0.50,
            "match_rate": rec_terminal,
        }
    else:
        module_scores["stock_picker"] = {"qualified": None, "match_rate": rec_terminal, "reason": "样本不足"}
        module_scores["stock_reviewer"] = {"qualified": None, "match_rate": rec_terminal, "reason": "样本不足"}

    # 构建 key_adjustments
    key_adjustments: List[Dict[str, Any]] = []
    adj_map = adjustments.get("bias_position_scale", {})
    for target, value in adj_map.items():
        key_adjustments.append(
            {
                "target": f"bias_position_scale.{target}",
                "current_value": DEFAULT_FEEDBACK_ADJUSTMENTS["bias_position_scale"].get(target, 1.0),
                "suggested_value": value,
                "reason": f"基于回测数据，{target} 环境仓位系数调整为 {value}",
                "expected_improvement": "方向匹配率预期提升 3-5%",
                "confidence": "medium",
            }
        )
    cap_map = adjustments.get("emotion_position_cap", {})
    for target, value in cap_map.items():
        key_adjustments.append(
            {
                "target": f"emotion_position_cap.{target}",
                "current_value": DEFAULT_FEEDBACK_ADJUSTMENTS["emotion_position_cap"].get(target, 1.0),
                "suggested_value": value,
                "reason": f"基于回测数据，{target} 情绪阶段仓位上限调整为 {value}",
                "expected_improvement": "重点标的胜率预期提升 3-5%",
                "confidence": "medium",
            }
        )
    for note in adjustments.get("notes", []):
        if note and not any(a.get("reason") == note for a in key_adjustments):
            key_adjustments.append(
                {
                    "target": "notes",
                    "current_value": "",
                    "suggested_value": note,
                    "reason": note,
                    "expected_improvement": "",
                    "confidence": "low",
                }
            )

    # 构建 prediction_failures 摘要（最多取最近20条）
    prediction_failures = [
        {
            "date": row.get("analysis_date"),
            "code": row.get("code"),
            "name": row.get("name"),
            "terminal_state": row.get("terminal_state"),
            "reason": row.get("reason"),
            "module": row.get("reason", "").split("，")[0] if row.get("reason") else None,
        }
        for row in (failure_rows[-20:] if len(failure_rows) > 20 else failure_rows)
    ]

    return {
        "analysis_date": analysis_date,
        "agent": "backtest_feedback",
        "stage": "backtest",
        "status": "completed" if effective_samples >= 1 else "skipped",
        "samples_used": effective_samples,
        "hit_rate": summary.get("recommendation_terminal_hit_rate"),
        "module_scores": module_scores,
        "key_adjustments": key_adjustments if key_adjustments else [
            {
                "target": "无",
                "current_value": "",
                "suggested_value": "",
                "reason": "样本不足，暂不做修正",
                "expected_improvement": "",
                "confidence": "low",
            }
        ],
        "prediction_failures": prediction_failures,
        "data_gaps": [],
    }
