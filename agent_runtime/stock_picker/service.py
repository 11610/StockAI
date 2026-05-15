"""Stock picker service wrappers for agent-facing candidate selection."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import akshare as ak
import numpy as np
import pandas as pd

from agent_runtime.analysis_logging import log_reasoning_event, record_error_event, resolve_analysis_date, ProcessContext, ProcessComplianceError
from agent_runtime.browser_scraper import fetch_stock_history_playwright, fetch_stock_news_playwright, fetch_sector_boards_playwright
from agent_runtime.config_loader import THRESHOLDS
from analysis.fundamental import fundamental_analyzer
from analysis.ultimate_strategy import StockCandidate


# === 轨道分轨阈值 ===
TRACK_A_PCT_MIN = THRESHOLDS["track"]["A"]["pct_min"]
TRACK_A_PCT_MAX = THRESHOLDS["track"]["A"]["pct_max"]
TRACK_B_PCT_MAX = THRESHOLDS["track"]["B"]["pct_max"]

# === 历史行情参数 ===
PRICE_HISTORY_DAYS = THRESHOLDS["technical"]["price_history_days"]
MIN_KLINE_DAYS = THRESHOLDS["technical"]["min_kline_days"]

# === MA参数 ===
MA5_DAYS = THRESHOLDS["technical"]["ma"]["short"]
MA20_DAYS = THRESHOLDS["technical"]["ma"]["medium"]
MA60_DAYS = THRESHOLDS["technical"]["ma"]["long"]

# === 启动与过热阈值 ===
LAUNCH_DAYS_OVERHEAT = THRESHOLDS["technical"]["overheat"]["launch_days"]
CUM_20D_OVERHEAT = THRESHOLDS["technical"]["overheat"]["cum_20d_pct"]

# === MA评分矩阵 ===
MA_SCORE_BULL = THRESHOLDS["technical"]["ma_score"]["bull"]
MA_SCORE_BEAR = THRESHOLDS["technical"]["ma_score"]["bear"]
MA_SCORE_UP = THRESHOLDS["technical"]["ma_score"]["up"]
MA_SCORE_ABOVE_MA20 = THRESHOLDS["technical"]["ma_score"]["above_ma20"]
MA_SCORE_BELOW_MA20 = THRESHOLDS["technical"]["ma_score"]["below_ma20"]

# === 量比评分矩阵 ===
VOL_RATIO_EXCELLENT = THRESHOLDS["technical"]["vol_ratio"]["excellent"]
VOL_RATIO_GOOD = THRESHOLDS["technical"]["vol_ratio"]["good"]
VOL_RATIO_LOW = THRESHOLDS["technical"]["vol_ratio"]["low"]
TODAY_PCT_EXCELLENT = THRESHOLDS["technical"]["today_pct_excellent"]
_VOL = THRESHOLDS["technical"]["vol_score"]
VOL_SCORE_EXCELLENT = _VOL["excellent"]
VOL_SCORE_GOOD = _VOL["good"]
VOL_SCORE_LOW = _VOL["low"]
VOL_SCORE_BAD = _VOL["bad"]
VOL_SCORE_NEUTRAL = _VOL["neutral"]

# === 位置评分矩阵（相对于30日高点百分比） ===
HIGH_30D_DAYS = THRESHOLDS["technical"]["high_30d_days"]
_POS = THRESHOLDS["technical"]["position_score"]
POS_NEAR_HIGH_MIN = _POS["near_high_min"]
POS_NEAR_HIGH_MAX = _POS["near_high_max"]
POS_PULLBACK_MIN = _POS["pullback_min"]
POS_DEEP_MIN = _POS["deep_min"]
POS_SCORE_NEAR_HIGH = _POS["near_high"]
POS_SCORE_PULLBACK = _POS["pullback"]
POS_SCORE_DEEP = _POS["deep"]
POS_SCORE_FAR = _POS["far"]

# === 技术面评分权重 ===
TECH_MA_WEIGHT = THRESHOLDS["technical"]["weights"]["ma"]
TECH_VOL_WEIGHT = THRESHOLDS["technical"]["weights"]["volume"]
TECH_POS_WEIGHT = THRESHOLDS["technical"]["weights"]["position"]
B_TRACK_BONUS = THRESHOLDS["technical"]["b_track_bonus"]
B_TRACK_VOL_RATIO_THRESHOLD = THRESHOLDS["technical"]["b_track_vol_ratio_threshold"]
B_TRACK_VOL_5D_RATIO = THRESHOLDS["technical"]["b_track_vol_5d_ratio"]

# === 周期阶段判断阈值 ===
_CYCLE = THRESHOLDS["cycle"]
CYCLE_RECOVERY_LAUNCH_MAX = _CYCLE["recovery"]["launch_max"]
CYCLE_RECOVERY_CUM20D_MAX = _CYCLE["recovery"]["cum20d_max"]
CYCLE_EXPANSION_LAUNCH_MAX = _CYCLE["expansion"]["launch_max"]
CYCLE_EXPANSION_CUM20D_MAX = _CYCLE["expansion"]["cum20d_max"]
CYCLE_OVERHEAT_LAUNCH_MIN = _CYCLE["overheat"]["launch_min"]
CYCLE_OVERHEAT_CUM20D_MIN = _CYCLE["overheat"]["cum20d_min"]
CYCLE_CONFIDENCE_RECOVERY = _CYCLE["recovery"]["confidence"]
CYCLE_CONFIDENCE_EXPANSION = _CYCLE["expansion"]["confidence"]
CYCLE_CONFIDENCE_BASE = _CYCLE["base_confidence"]
CYCLE_CONFIDENCE_OVERHEAT = _CYCLE["overheat"]["confidence"]

# === 轨道技术分淘汰阈值 ===
A_TRACK_TECH_MIN = THRESHOLDS["track_tech_min"]["A"]
B_TRACK_TECH_MIN = THRESHOLDS["track_tech_min"]["B"]

# === 综合评分权重 ===
COMPOSITE_MACRO_WEIGHT = THRESHOLDS["composite_weights"]["macro"]
COMPOSITE_TECH_WEIGHT = THRESHOLDS["composite_weights"]["technical"]
COMPOSITE_FUNDAMENTAL_WEIGHT = THRESHOLDS["composite_weights"]["fundamental"]
COMPOSITE_CYCLE_WEIGHT = THRESHOLDS["composite_weights"]["cycle"]

# === 宏观基础分 ===
MACRO_BASE_BULLISH = THRESHOLDS["macro_base_score"]["bullish"]
MACRO_BASE_NEUTRAL = THRESHOLDS["macro_base_score"]["neutral"]
MACRO_BASE_BEARISH = THRESHOLDS["macro_base_score"]["bearish"]

# === 基本面权重 ===
FUNDAMENTAL_VALUATION_WEIGHT = THRESHOLDS["fundamental_weights"]["valuation"]
FUNDAMENTAL_QUALITY_WEIGHT = THRESHOLDS["fundamental_weights"]["quality"]

# === 叙事评分 ===
NARRATIVE_SCORE_GOOD = THRESHOLDS["narrative"]["good"]
NARRATIVE_SCORE_DEFAULT = THRESHOLDS["narrative"]["default"]

# === 信号阈值 ===
SIGNAL_STRONG_BUY_MIN = THRESHOLDS["signal"]["strong_buy_min"]
SIGNAL_BUY_MIN = THRESHOLDS["signal"]["buy_min"]

# === 止损止盈 ===
_RISK = THRESHOLDS["risk"]
STOP_LOSS_MA20_RATIO = _RISK["stop_loss_ma20_ratio"]
TAKE_PROFIT_A_RATIO = _RISK["take_profit_A_ratio"]
TAKE_PROFIT_B_RATIO = _RISK["take_profit_B_ratio"]
POSITION_BULLISH = _RISK["position_bullish"]
POSITION_BEARISH = _RISK["position_bearish"]

# === 涨幅上限（排除） ===
MAX_TODAY_PCT = THRESHOLDS["track"]["exclude_today_pct_above"]

# === 选股限制 ===
DEFAULT_LIMIT_PER_TRACK = THRESHOLDS["track"]["limit_per_track"]

# === 频率控制 ===
API_RATE_LIMIT_SLEEP = THRESHOLDS["api"]["rate_limit_sleep"]


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(str(value).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return default


def _match_column(df: pd.DataFrame, keywords: List[str]) -> Optional[str]:
    for column in df.columns:
        text = str(column)
        if all(keyword in text for keyword in keywords):
            return column
    return None


def _normalize_board_name(value: Any) -> str:
    return str(value or "").replace(" ", "").replace("　", "").strip()


def _choose_first_available_column(df: pd.DataFrame, candidates: Sequence[str]) -> Optional[str]:
    for name in candidates:
        if name in df.columns:
            return name
    return None


def _build_board_catalog(df: pd.DataFrame, source_type: str) -> Dict[str, Dict[str, Any]]:
    if df is None or df.empty:
        return {}

    name_column = (
        _match_column(df, ["板块", "名称"])
        or _choose_first_available_column(df, ["板块名称", "名称"])
    )
    code_column = (
        _match_column(df, ["板块", "代码"])
        or _choose_first_available_column(df, ["板块代码", "代码"])
    )
    if name_column is None:
        return {}

    catalog: Dict[str, Dict[str, Any]] = {}
    for _, row in df.iterrows():
        board_name = str(row.get(name_column, "")).strip()
        if not board_name:
            continue
        normalized = _normalize_board_name(board_name)
        if not normalized:
            continue
        catalog[normalized] = {
            "source_type": source_type,
            "resolved_board_name": board_name,
            "resolved_board_code": str(row.get(code_column, "")).strip() if code_column else "",
        }
    return catalog


def _load_board_catalogs(
    context: Optional[ProcessContext] = None,
    analysis_date: Optional[str] = None,
) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """加载板块清单，支持三级降级：指标仓库 -> akshare -> 上游产物 -> 浏览器。

    若全部降级失败，返回空 catalogs 并记录 data_gap，由上层 Agent 启用第四级（AI 模型推理）兜底。

    参数：
        context: ProcessContext，用于指标仓库读写
        analysis_date: 分析日期，用于读取上游产物
    """
    catalogs: Dict[str, Dict[str, Dict[str, Any]]] = {}
    data_date = analysis_date or date.today().isoformat()

    # -------------------------------------------------------------------------
    # 第零级：指标仓库缓存
    # -------------------------------------------------------------------------
    if context is not None:
        for source_type in ("industry", "concept"):
            cached, audit = context.read_indicator(
                indicator_type=f"board_catalog_{source_type}",
                data_date=data_date,
                indicator_key="catalog",
                audit=True,
            )
            if cached is not None and cached.get("catalog"):
                catalogs[source_type] = cached["catalog"]
                log_reasoning_event(
                    service="stock_picker",
                    stage="load_board_catalogs",
                    analysis_date=analysis_date,
                    payload={
                        "source_type": source_type,
                        "source": "indicator_store",
                        "audit_status": audit.get("status"),
                        "count": len(cached["catalog"]),
                    },
                )

    if catalogs:
        return catalogs

    # -------------------------------------------------------------------------
    # 第一级：akshare 主数据源
    # -------------------------------------------------------------------------
    for source_type, loader in (
        ("industry", ak.stock_board_industry_name_em),
        ("concept", ak.stock_board_concept_name_em),
    ):
        try:
            catalog_df = loader()
            catalog = _build_board_catalog(catalog_df, source_type=source_type)
            if catalog:
                catalogs[source_type] = catalog
                # 写入指标仓库供后续复用
                if context is not None:
                    context.write_indicator(
                        indicator_type=f"board_catalog_{source_type}",
                        data_date=data_date,
                        indicator_key="catalog",
                        data={"catalog": catalog},
                        source=f"akshare.{loader.__name__}",
                        is_realtime=False,
                    )
        except Exception as exc:
            record_error_event(
                service="stock_picker",
                stage="load_board_catalogs",
                error=exc,
                error_key=f"stock_picker.board_catalog_{source_type}_fetch_failed",
                context={"source_type": source_type},
                impact="在线板块清单拉取失败，尝试降级到上游产物。",
                workflow_fix="akshare失败时降级到上游sector产物或指标仓库缓存。",
            )

    if catalogs:
        return catalogs

    # -------------------------------------------------------------------------
    # 第二级：从上游 sector_scout 产物读取板块信息
    # -------------------------------------------------------------------------
    if analysis_date:
        try:
            sector_product_path = Path("data/products") / f"sector_{analysis_date}.json"
            if sector_product_path.exists():
                sector_product = json.loads(sector_product_path.read_text(encoding="utf-8"))
                sectors = sector_product.get("sectors", [])
                for s in sectors:
                    sector_name = s.get("sector", "").strip()
                    if not sector_name:
                        continue
                    normalized = _normalize_board_name(sector_name)
                    if not normalized:
                        continue
                    # 尝试判断是行业板块还是概念板块（默认industry）
                    source_type = "industry"
                    catalogs.setdefault(source_type, {})[normalized] = {
                        "source_type": source_type,
                        "resolved_board_name": sector_name,
                        "resolved_board_code": "",
                        "from_upstream": True,
                    }
                if catalogs:
                    log_reasoning_event(
                        service="stock_picker",
                        stage="load_board_catalogs",
                        analysis_date=analysis_date,
                        payload={
                            "source": "upstream_sector_product",
                            "count": sum(len(c) for c in catalogs.values()),
                        },
                    )
        except Exception as exc:
            record_error_event(
                service="stock_picker",
                stage="load_board_catalogs",
                error=exc,
                error_key="stock_picker.board_catalog_upstream_failed",
                context={"analysis_date": analysis_date},
                impact="上游产物读取失败。",
                workflow_fix="检查sector产物文件是否存在且格式正确。",
            )

    if catalogs:
        return catalogs

    # -------------------------------------------------------------------------
    # 第三级：浏览器降级（Playwright）
    # -------------------------------------------------------------------------
    try:
        sector_df = fetch_sector_boards_playwright()
        if sector_df is not None and not sector_df.empty:
            source_type = "industry"
            catalog = _build_board_catalog(sector_df, source_type=source_type)
            if catalog:
                catalogs[source_type] = catalog
                log_reasoning_event(
                    service="stock_picker",
                    stage="load_board_catalogs",
                    analysis_date=analysis_date,
                    payload={
                        "source": "playwright_sector_boards",
                        "source_type": source_type,
                        "count": len(catalog),
                    },
                )
                if context is not None:
                    context.write_indicator(
                        indicator_type=f"board_catalog_{source_type}",
                        data_date=data_date,
                        indicator_key="catalog",
                        data={"catalog": catalog},
                        source="playwright.fetch_sector_boards_playwright",
                        is_realtime=False,
                    )
    except Exception as exc:
        record_error_event(
            service="stock_picker",
            stage="load_board_catalogs",
            error=exc,
            error_key="stock_picker.board_catalog_playwright_failed",
            context={},
            impact="浏览器降级获取板块列表失败，返回空 catalogs + data_gap，由上层 Agent 启用第四级（AI 模型推理）兜底。",
            workflow_fix="Playwright失败时返回空 catalogs 并记录 data_gap，Agent 根据 prompt 中的第四级策略使用模型知识生成板块列表或跳过选股。",
        )

    if catalogs:
        return catalogs

    # -------------------------------------------------------------------------
    # 全部降级失败：返回空 catalogs，由上层 Agent 启用第四级（AI 模型推理）兜底
    # -------------------------------------------------------------------------
    record_error_event(
        service="stock_picker",
        stage="load_board_catalogs",
        error=RuntimeError("板块清单全部降级失败"),
        error_key="stock_picker.board_catalog_all_fallbacks_exhausted",
        context={"analysis_date": analysis_date},
        impact="所有数据源（akshare、上游产物、浏览器）均无法获取板块清单，需由上层 Agent 启用AI模型推理兜底。",
        workflow_fix="由Agent prompt中的第四级（AI模型推理）基于模型知识生成板块列表，或标记data_gap跳过选股。",
    )
    # 空 catalogs 会由调用方（如 pick_stock_candidates）检测并记录 data_gaps
    return catalogs


def _resolve_sector_meta(sector: str, catalogs: Dict[str, Dict[str, Dict[str, Any]]]) -> Dict[str, Any]:
    normalized = _normalize_board_name(sector)
    for source_type in ("industry", "concept"):
        catalog = catalogs.get(source_type, {})
        resolved = catalog.get(normalized)
        if resolved:
            return {
                "requested_sector": sector,
                "resolved": True,
                **resolved,
            }
    return {
        "requested_sector": sector,
        "resolved": False,
        "source_type": None,
        "resolved_board_name": None,
        "resolved_board_code": None,
    }


def _normalize_constituents(
    df: pd.DataFrame,
    sector: str,
    source_meta: Dict[str, Any],
    pct_default: float = 0.0,
    pct_source: str = "live",
) -> List[Dict[str, Any]]:
    if df is None or df.empty:
        return []

    pct_column = _match_column(df, ["涨跌", "幅"]) or _choose_first_available_column(df, ["涨跌幅"])
    records: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        code = str(row.get("代码", row.get("股票代码", ""))).strip()
        name = str(row.get("名称", row.get("股票名称", ""))).strip()
        if not code or not name or "ST" in name or "*" in name:
            continue

        today_pct = pct_default
        if pct_column:
            today_pct = _safe_float(row.get(pct_column), pct_default)
        if today_pct > MAX_TODAY_PCT:
            continue

        records.append(
            {
                "code": code,
                "name": name,
                "sector": sector,
                "today_pct": today_pct,
                "sector_source_meta": {
                    **source_meta,
                    "pct_source": pct_source,
                },
            }
        )
    return records


def _load_price_history(code: str, days: int = PRICE_HISTORY_DAYS) -> pd.DataFrame:
    start_date = (date.today() - timedelta(days=days)).strftime("%Y%m%d")
    end_date = date.today().strftime("%Y%m%d")
    try:
        hist = ak.stock_zh_a_hist(
            symbol=code,
            period="daily",
            start_date=start_date,
            end_date=end_date,
            adjust="qfq",
        )
    except Exception as exc:
        record_error_event(
            service="stock_picker",
            stage="_load_price_history",
            error=exc,
            error_key="stock_picker.price_history_fetch_failed",
            context={"code": code, "days": days},
            impact="无法生成技术面快照，尝试浏览器降级。",
            workflow_fix="akshare失败时降级到Playwright抓取。",
        )
        hist = None

    if hist is None or hist.empty:
        # 降级到 Playwright
        try:
            hist = fetch_stock_history_playwright(code, days=days)
        except Exception as exc2:
            record_error_event(
                service="stock_picker",
                stage="_load_price_history_playwright",
                error=exc2,
                error_key="stock_picker.price_history_playwright_failed",
                context={"code": code, "days": days},
                impact="浏览器降级也失败，该候选将被跳过。",
                workflow_fix="Playwright失败时跳过该候选，记录data_gap。",
            )
            return pd.DataFrame(columns=["date", "close", "volume", "turnover"])

    if hist is None or hist.empty:
        return pd.DataFrame(columns=["date", "close", "volume", "turnover"])

    rename_map = {
        "日期": "date",
        "收盘": "close",
        "成交量": "volume",
        "换手率": "turnover",
    }
    normalized = hist.rename(columns=rename_map).copy()
    if "date" in normalized.columns:
        normalized["date"] = pd.to_datetime(normalized["date"])
    for column in ("close", "volume", "turnover"):
        if column in normalized.columns:
            normalized[column] = pd.to_numeric(normalized[column], errors="coerce")
    return normalized.dropna(subset=["close"]).reset_index(drop=True)


def load_sector_constituents(
    sectors: Sequence[str],
    analysis_date: Optional[str] = None,
    context: Optional[ProcessContext] = None,
) -> List[Dict[str, Any]]:
    candidates: Dict[str, Dict[str, Any]] = {}
    catalogs = _load_board_catalogs(context=context, analysis_date=analysis_date)

    for sector in sectors:
        source_meta = _resolve_sector_meta(sector, catalogs)
        if not source_meta.get("resolved"):
            log_reasoning_event(
                service="stock_picker",
                stage="sector_resolution_failed",
                analysis_date=analysis_date,
                payload={
                    "requested_sector": sector,
                    "reason": "板块名称未通过行业/概念清单校验，已跳过。",
                },
            )
            continue

        fetcher = ak.stock_board_industry_cons_em if source_meta.get("source_type") == "industry" else ak.stock_board_concept_cons_em

        try:
            constituents_df = fetcher(symbol=str(source_meta.get("resolved_board_name")))
            live_records = _normalize_constituents(
                constituents_df,
                sector=sector,
                source_meta={
                    **source_meta,
                    "constituent_source": "live_board_cons",
                },
            )
        except Exception as exc:
            record_error_event(
                service="stock_picker",
                stage="load_sector_constituents",
                error=exc,
                error_key="stock_picker.sector_constituents_fetch_failed",
                context=source_meta,
                impact="该板块在线成分股获取失败，已跳过该板块。",
                workflow_fix="宁缺毋滥：找不到就跳过，不使用缓存或兜底。",
            )
            continue

        if not live_records:
            log_reasoning_event(
                service="stock_picker",
                stage="sector_constituents_skipped",
                analysis_date=analysis_date,
                payload={
                    **source_meta,
                    "requested_sector": sector,
                    "reason": "在线成分股为空或不可用，已跳过该板块。",
                },
            )
            continue

        log_reasoning_event(
            service="stock_picker",
            stage="sector_constituents_resolved",
            analysis_date=analysis_date,
            payload={
                **source_meta,
                "requested_sector": sector,
                "constituent_source": "live_board_cons",
                "constituent_count": len(live_records),
            },
        )

        for record in live_records:
            normalized_meta = {
                **record.get("sector_source_meta", {}),
                "requested_sector": sector,
                "resolved_board_name": source_meta.get("resolved_board_name"),
                "resolved_board_code": source_meta.get("resolved_board_code"),
                "source_type": source_meta.get("source_type"),
                "constituent_source": "live_board_cons",
            }
            candidates[record["code"]] = {
                **record,
                "sector_source_meta": normalized_meta,
            }

    return list(candidates.values())


def build_stock_context(code: str, name: Optional[str] = None, sector: str = "未指定板块") -> Dict[str, Any]:
    analysis = fundamental_analyzer.analyze_stock(code, name=name or code)
    valuation = analysis.get("valuation", {})
    quality = analysis.get("quality", {})
    return {
        "code": code,
        "name": analysis.get("name", name or code),
        "sector": sector,
        "price_df": analysis.get("daily_df"),
        "analysis": analysis,
        "realtime": analysis.get("realtime", {}),
        "pe": valuation.get("pe"),
        "pb": valuation.get("pb"),
        "debt_ratio": quality.get("debt_ratio"),
        "cf_ratio": analysis.get("story", {}).get("cashflow_ratio"),
    }


def build_track_pools(
    sectors: Sequence[str],
    analysis_date: Optional[str] = None,
    context: Optional[ProcessContext] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    track_a: List[Dict[str, Any]] = []
    track_b: List[Dict[str, Any]] = []

    for entry in load_sector_constituents(sectors, analysis_date=analysis_date, context=context):
        if TRACK_A_PCT_MIN <= entry["today_pct"] <= TRACK_A_PCT_MAX:
            track_a.append({**entry, "track": "A"})
        elif entry["today_pct"] < TRACK_B_PCT_MAX:
            track_b.append({**entry, "track": "B"})

    return {"A": track_a, "B": track_b}


def analyze_candidate_technical(code: str, track_type: str = "A") -> Dict[str, Any]:
    price_df = _load_price_history(code)
    if price_df.empty or len(price_df) < MIN_KLINE_DAYS:
        return {
            "passed": False,
            "reject_reason": f"历史行情不足{MIN_KLINE_DAYS}日，无法完成技术面评估。",
        }

    close = price_df["close"].values.astype(float)
    volume = price_df["volume"].fillna(0.0).values.astype(float)
    turnover = price_df["turnover"].fillna(0.0).values.astype(float) if "turnover" in price_df.columns else np.zeros_like(close)

    current = float(close[-1])
    ma5 = float(np.mean(close[-MA5_DAYS:]))
    ma20 = float(np.mean(close[-MA20_DAYS:]))
    ma60 = float(np.mean(close[-MA60_DAYS:])) if len(close) >= MA60_DAYS else ma20

    pct_arr = [(close[i] / close[i - 1] - 1) * 100 for i in range(1, len(close))]
    launch_days = 0
    for pct in reversed(pct_arr):
        if pct > 0:
            launch_days += 1
        else:
            break

    cum_20d = (close[-1] / close[-MA20_DAYS] - 1) * 100 if len(close) >= MA20_DAYS else 0.0
    if track_type.upper() == "A" and (launch_days >= LAUNCH_DAYS_OVERHEAT or cum_20d > CUM_20D_OVERHEAT):
        return {
            "passed": False,
            "reject_reason": f"A轨过热，启动天数={launch_days}，20日涨幅={cum_20d:.1f}% 。",
        }

    if current > ma5 > ma20 > ma60:
        ma_score, ma_status = MA_SCORE_BULL, "多头排列"
    elif current < ma5 < ma20 < ma60:
        ma_score, ma_status = MA_SCORE_BEAR, "空头排列"
    elif ma5 > ma20:
        ma_score, ma_status = MA_SCORE_UP, "均线向上"
    elif current > ma20:
        ma_score, ma_status = MA_SCORE_ABOVE_MA20, "站上MA20"
    else:
        ma_score, ma_status = MA_SCORE_BELOW_MA20, "低于MA20"

    vol_5d = float(np.mean(volume[-(MA5_DAYS + 1):-1])) if len(volume) >= MA5_DAYS + 1 else float(volume[-1])
    vol_20d = float(np.mean(volume[-(MA20_DAYS + 1):-1])) if len(volume) >= MA20_DAYS + 1 else vol_5d
    vol_ratio = float(volume[-1] / (vol_5d + 1e-9))
    b_track_bonus = B_TRACK_BONUS if track_type.upper() == "B" and vol_5d < vol_20d * B_TRACK_VOL_5D_RATIO and vol_ratio > B_TRACK_VOL_RATIO_THRESHOLD else 0

    today_pct = (close[-1] / close[-2] - 1) * 100 if len(close) >= 2 else 0.0
    if vol_ratio >= VOL_RATIO_EXCELLENT and today_pct > TODAY_PCT_EXCELLENT:
        vol_score = VOL_SCORE_EXCELLENT
    elif vol_ratio >= VOL_RATIO_GOOD and today_pct > 0:
        vol_score = VOL_SCORE_GOOD
    elif vol_ratio < VOL_RATIO_LOW and today_pct > 0:
        vol_score = VOL_SCORE_LOW
    elif vol_ratio >= VOL_RATIO_EXCELLENT and today_pct < 0:
        vol_score = VOL_SCORE_BAD
    else:
        vol_score = VOL_SCORE_NEUTRAL

    high_30d = float(np.max(close[-HIGH_30D_DAYS:])) if len(close) >= HIGH_30D_DAYS else current
    pos_pct = (current / high_30d - 1) * 100
    if POS_NEAR_HIGH_MIN <= pos_pct <= POS_NEAR_HIGH_MAX:
        pos_score = POS_SCORE_NEAR_HIGH
    elif POS_PULLBACK_MIN <= pos_pct < POS_NEAR_HIGH_MIN:
        pos_score = POS_SCORE_PULLBACK
    elif POS_DEEP_MIN <= pos_pct < POS_PULLBACK_MIN:
        pos_score = POS_SCORE_DEEP
    else:
        pos_score = POS_SCORE_FAR

    tech_score = ma_score * TECH_MA_WEIGHT + vol_score * TECH_VOL_WEIGHT + pos_score * TECH_POS_WEIGHT + b_track_bonus
    return {
        "passed": True,
        "tech_score": round(min(100, tech_score), 1),
        "ma_status": ma_status,
        "vol_ratio": round(vol_ratio, 2),
        "current_price": round(current, 2),
        "launch_days": launch_days,
        "cum_20d": round(cum_20d, 1),
        "ma20": round(ma20, 2),
        "turnover_today": round(float(turnover[-1]) if len(turnover) else 0.0, 2),
    }


def apply_cycle_gate(track_type: str, technical: Dict[str, Any], macro_rating: str) -> Dict[str, Any]:
    tech_score = technical["tech_score"]
    ma_status = technical["ma_status"]
    launch_days = technical["launch_days"]
    cum_20d = technical["cum_20d"]

    phase = "观察"
    confidence = 50
    if ma_status == "多头排列" and launch_days <= CYCLE_RECOVERY_LAUNCH_MAX and cum_20d < CYCLE_RECOVERY_CUM20D_MAX:
        phase, confidence = "复苏早期", CYCLE_CONFIDENCE_RECOVERY
    elif ma_status in ("多头排列", "均线向上") and launch_days <= CYCLE_EXPANSION_LAUNCH_MAX and cum_20d < CYCLE_EXPANSION_CUM20D_MAX:
        phase, confidence = "扩张中段", CYCLE_CONFIDENCE_EXPANSION
    elif ma_status == "站上MA20":
        phase, confidence = "筑底观察", CYCLE_CONFIDENCE_BASE
    elif launch_days >= CYCLE_OVERHEAT_LAUNCH_MIN or cum_20d >= CYCLE_OVERHEAT_CUM20D_MIN:
        phase, confidence = "过热末段", CYCLE_CONFIDENCE_OVERHEAT

    if macro_rating == "偏空" and phase not in ("筑底观察", "复苏早期"):
        return {
            "passed": False,
            "cycle_phase": phase,
            "cycle_confidence": confidence,
            "reject_reason": f"宏观偏空，仅保留筑底观察/复苏早期，当前阶段为{phase}。",
        }
    if track_type.upper() == "A" and tech_score < A_TRACK_TECH_MIN:
        return {
            "passed": False,
            "cycle_phase": phase,
            "cycle_confidence": confidence,
            "reject_reason": f"A轨技术分不足{A_TRACK_TECH_MIN}，当前为{tech_score}。",
        }
    if track_type.upper() == "B" and tech_score < B_TRACK_TECH_MIN:
        return {
            "passed": False,
            "cycle_phase": phase,
            "cycle_confidence": confidence,
            "reject_reason": f"B轨技术分不足50，当前为{tech_score}。",
        }
    if phase == "过热末段":
        return {
            "passed": False,
            "cycle_phase": phase,
            "cycle_confidence": confidence,
            "reject_reason": "周期阶段为过热末段，按规则排除。",
        }
    return {
        "passed": True,
        "cycle_phase": phase,
        "cycle_confidence": confidence,
    }


def _load_margin_trend(code: str) -> Optional[float]:
    """尝试获取个股融资余额趋势（近5日变化率%）。"""
    try:
        # 沪市/深市融资余额明细
        from datetime import timedelta
        for offset in range(5):
            d = date.today() - timedelta(days=offset)
            if code.startswith("6"):
                df = ak.stock_margin_detail_sse(date=d.strftime("%Y%m%d"))
            else:
                df = ak.stock_margin_detail_szse(date=d.strftime("%Y%m%d"))
            if df is not None and not df.empty:
                code_col = _match_column(df, ["代码"]) or _choose_first_available_column(df, ["证券代码", "代码"])
                margin_col = _match_column(df, ["融资余额"]) or _choose_first_available_column(df, ["融资余额", "本日融资余额"])
                if code_col and margin_col:
                    row = df[df[code_col].astype(str).str.strip() == code]
                    if not row.empty:
                        return _safe_float(row.iloc[0][margin_col])
    except Exception:
        pass
    return None


def _load_fund_flow_5d(code: str) -> Optional[float]:
    """尝试获取个股近5日主力资金净流入（单位：万元）。"""
    try:
        df = ak.stock_individual_fund_flow_rank(individual=True)
        if df is not None and not df.empty:
            code_col = _match_column(df, ["代码"]) or _choose_first_available_column(df, ["代码", "股票代码"])
            fund_col = _match_column(df, ["5日主力净流入"]) or _choose_first_available_column(df, ["5日主力净流入", "5日净流入"])
            if code_col and fund_col:
                row = df[df[code_col].astype(str).str.strip() == code]
                if not row.empty:
                    return _safe_float(row.iloc[0][fund_col])
    except Exception:
        pass
    return None


def _build_candidate_result(entry: Dict[str, Any], technical: Dict[str, Any], cycle_meta: Dict[str, Any], macro_rating: str) -> Dict[str, Any]:
    macro_base = {"偏多": MACRO_BASE_BULLISH, "中性": MACRO_BASE_NEUTRAL, "偏空": MACRO_BASE_BEARISH}.get(macro_rating, MACRO_BASE_NEUTRAL)
    try:
        analysis = fundamental_analyzer.analyze_stock(entry["code"], name=entry["name"])
        projection = fundamental_analyzer.estimate_profit_market_cap(entry["code"], cycle_phase=cycle_meta["cycle_phase"])
    except Exception as exc:
        record_error_event(
            service="stock_picker",
            stage="_build_candidate_result",
            error=exc,
            error_key="stock_picker.fundamental_analysis_failed",
            context={"code": entry["code"], "name": entry["name"], "sector": entry["sector"]},
            impact="基本面分析失败，候选保留但估值锚降级为空。",
            workflow_fix="基本面或利润测算失败时降级为空估值锚，保留技术面候选，不中断整轮选股。",
        )
        analysis = {
            "name": entry["name"],
            "valuation": {},
            "quality": {},
            "story": {},
            "realtime": {},
        }
        projection = {}

    valuation_score = analysis["valuation"].get("score", 50)
    quality_score = analysis["quality"].get("score", 50)
    fundamental_score = round(valuation_score * FUNDAMENTAL_VALUATION_WEIGHT + quality_score * FUNDAMENTAL_QUALITY_WEIGHT, 1)
    cycle_score = float(cycle_meta["cycle_confidence"])
    narrative_score = NARRATIVE_SCORE_GOOD if cycle_meta["cycle_phase"] in ("复苏早期", "扩张中段") else NARRATIVE_SCORE_DEFAULT
    composite_score = round(macro_base * COMPOSITE_MACRO_WEIGHT + technical["tech_score"] * COMPOSITE_TECH_WEIGHT + fundamental_score * COMPOSITE_FUNDAMENTAL_WEIGHT + cycle_score * COMPOSITE_CYCLE_WEIGHT, 1)

    signal = "强烈买入" if composite_score >= SIGNAL_STRONG_BUY_MIN else "买入" if composite_score >= SIGNAL_BUY_MIN else "观望"
    entry_price = technical["current_price"]
    stop_loss = round(technical["ma20"] * STOP_LOSS_MA20_RATIO, 2)
    take_profit = round(entry_price * (TAKE_PROFIT_A_RATIO if entry["track"] == "A" else TAKE_PROFIT_B_RATIO), 2)
    candidate = StockCandidate(
        code=entry["code"],
        name=entry["name"],
        track=entry["track"],
        composite_score=composite_score,
        tech_score=technical["tech_score"],
        fundamental_score=fundamental_score,
        cycle_score=cycle_score,
        narrative_score=narrative_score,
        entry_price=entry_price,
        stop_loss_price=stop_loss,
        take_profit_price=take_profit,
        reason=f"{entry['sector']} | {cycle_meta['cycle_phase']} | {signal}",
    )

    return {
        "code": entry["code"],
        "name": entry["name"],
        "sector": entry["sector"],
        "sector_source_meta": entry.get("sector_source_meta", {}),
        "track": entry["track"],
        "today_pct": entry["today_pct"],
        "candidate": asdict(candidate),
        "signal": {
            "signal": signal,
            "score": composite_score,
            "suggested_position": POSITION_BULLISH if macro_rating != "偏空" else POSITION_BEARISH,
        },
        "technical": {**technical, **cycle_meta},
        "analysis": analysis,
        "projection": projection,
        "gain_20d": technical["cum_20d"],
        "turnover_today": technical["turnover_today"],
        "margin_trend": _load_margin_trend(entry["code"]),
        "fund_flow_5d": _load_fund_flow_5d(entry["code"]),
        "news_text": "",
    }


def pick_stock_candidates(
    sectors: Optional[Sequence[str]] = None,
    codes: Optional[Sequence[str]] = None,
    macro_rating: str = "中性",
    limit_per_track: int = DEFAULT_LIMIT_PER_TRACK,
    analysis_date: Optional[str] = None,
    context: Optional[ProcessContext] = None,
) -> List[Dict[str, Any]]:
    import time
    time.sleep(API_RATE_LIMIT_SLEEP)  # 频率控制

    if context is None:
        raise ProcessComplianceError(
            "pick_stock_candidates 必须传入 ProcessContext。"
            "请在使用前创建 ProcessContext(analysis_date=..., task_name='stock_picker') 并传入。"
        )

    resolved_date = resolve_analysis_date(analysis_date)
    context.log_trace(
        service="stock_picker",
        stage="run_started",
        payload={
            "sectors": list(sectors or []),
            "codes": list(codes or []),
            "macro_rating": macro_rating,
            "limit_per_track": limit_per_track,
        },
    )

    pools = {"A": [], "B": []}
    if sectors:
        pools = build_track_pools(sectors, analysis_date=resolved_date, context=context)
    elif codes:
        pools["A"] = [
            {"code": str(code), "name": str(code), "sector": "未指定板块", "today_pct": 0.0, "track": "A"}
            for code in codes
        ]

    log_reasoning_event(
        service="stock_picker",
        stage="track_pools_built",
        analysis_date=resolved_date,
        payload={
            "track_a_count": len(pools["A"]),
            "track_b_count": len(pools["B"]),
            "track_a_codes": [entry["code"] for entry in pools["A"][:10]],
            "track_b_codes": [entry["code"] for entry in pools["B"][:10]],
        },
    )

    results_by_track: Dict[str, List[Dict[str, Any]]] = {"A": [], "B": []}
    for track_type, entries in pools.items():
        for entry in entries:
            try:
                technical = analyze_candidate_technical(entry["code"], track_type)
            except Exception as exc:
                record_error_event(
                    service="stock_picker",
                    stage="analyze_candidate_technical",
                    error=exc,
                    error_key="stock_picker.technical_pipeline_failed",
                    context={"code": entry["code"], "track": track_type},
                    impact="该候选技术面评估失败，已跳过。",
                    workflow_fix="单股技术评估失败时记录错误并跳过，不中断整轮选股。",
                )
                continue

            if not technical.get("passed"):
                log_reasoning_event(
                    service="stock_picker",
                    stage="candidate_rejected_technical",
                    analysis_date=resolved_date,
                    payload={
                        "code": entry["code"],
                        "name": entry["name"],
                        "sector": entry["sector"],
                        "track": track_type,
                        "today_pct": entry["today_pct"],
                        "reason": technical.get("reject_reason"),
                    },
                )
                continue

            cycle_meta = apply_cycle_gate(track_type, technical, macro_rating)
            if not cycle_meta.get("passed"):
                log_reasoning_event(
                    service="stock_picker",
                    stage="candidate_rejected_cycle",
                    analysis_date=resolved_date,
                    payload={
                        "code": entry["code"],
                        "name": entry["name"],
                        "sector": entry["sector"],
                        "track": track_type,
                        "technical": {
                            "tech_score": technical.get("tech_score"),
                            "ma_status": technical.get("ma_status"),
                            "launch_days": technical.get("launch_days"),
                            "cum_20d": technical.get("cum_20d"),
                        },
                        "cycle_phase": cycle_meta.get("cycle_phase"),
                        "reason": cycle_meta.get("reject_reason"),
                    },
                )
                continue

            try:
                result = _build_candidate_result(entry, technical, cycle_meta, macro_rating)
            except Exception as exc:
                record_error_event(
                    service="stock_picker",
                    stage="pick_stock_candidates",
                    error=exc,
                    error_key="stock_picker.candidate_pipeline_failed",
                    context={"code": entry["code"], "track": track_type, "sector": entry["sector"]},
                    impact="该候选在综合评分阶段失败，已跳过。",
                    workflow_fix="单股综合处理失败时跳过该票并继续后续候选，不重复执行失败路径。",
                )
                continue

            results_by_track[track_type].append(result)
            log_reasoning_event(
                service="stock_picker",
                stage="candidate_selected",
                analysis_date=resolved_date,
                payload={
                    "code": entry["code"],
                    "name": entry["name"],
                    "sector": entry["sector"],
                    "track": track_type,
                    "today_pct": entry["today_pct"],
                    "technical": {
                        "tech_score": technical.get("tech_score"),
                        "ma_status": technical.get("ma_status"),
                        "vol_ratio": technical.get("vol_ratio"),
                        "launch_days": technical.get("launch_days"),
                        "cum_20d": technical.get("cum_20d"),
                        "ma20": technical.get("ma20"),
                    },
                    "cycle": {
                        "cycle_phase": cycle_meta.get("cycle_phase"),
                        "cycle_confidence": cycle_meta.get("cycle_confidence"),
                    },
                    "final": {
                        "composite_score": result["candidate"].get("composite_score"),
                        "signal": result["signal"].get("signal"),
                        "reason": result["candidate"].get("reason"),
                    },
                },
            )

    for track_type in results_by_track:
        results_by_track[track_type].sort(key=lambda item: item["candidate"].get("composite_score", 0.0), reverse=True)

    selected = results_by_track["A"][:limit_per_track] + results_by_track["B"][:limit_per_track]
    context.log_trace(
        service="stock_picker",
        stage="run_finished",
        payload={
            "selected_count": len(selected),
            "selected_codes": [item["code"] for item in selected],
            "selected_a_count": min(limit_per_track, len(results_by_track["A"])),
            "selected_b_count": min(limit_per_track, len(results_by_track["B"])),
        },
    )

    # 收集 data_gaps
    data_gaps: List[Dict[str, Any]] = []
    for track_type, entries in pools.items():
        for entry in entries:
            if entry.get("margin_trend") is None:
                data_gaps.append({"field": "margin_trend", "code": entry["code"], "reason": "融资余额趋势获取失败"})
            if entry.get("fund_flow_5d") is None:
                data_gaps.append({"field": "fund_flow_5d", "code": entry["code"], "reason": "个股资金流5日数据获取失败"})

    # 强制落盘：将选股结果写入统一产物文件
    import json as _json
    context.write_product(
        f"stock_{resolved_date}.json",
        _json.dumps({
            "analysis_date": resolved_date,
            "agent": "stock_picker",
            "stage": "picker",
            "stocks": selected,
            "excluded": [
                {"code": entry["code"], "name": entry.get("name", entry["code"]), "reason": "技术面或周期门未通过"}
                for track_type, entries in pools.items()
                for entry in entries
                if entry["code"] not in {s["code"] for s in selected}
            ],
            "data_gaps": data_gaps,
        }, ensure_ascii=False, default=str),
    )
    context.register_stage(
        "picker",
        {"selected_count": len(selected), "codes": [s["code"] for s in selected]},
    )
    context.finalize()
    return selected


if __name__ == "__main__":
    import json
    from agent_runtime.analysis_logging import ProcessContext

    _ctx = ProcessContext(analysis_date="2026-05-08", task_name="picker_test")
    print(json.dumps(pick_stock_candidates(sectors=["半导体", "电池"], context=_ctx), ensure_ascii=False, indent=2, default=str))
