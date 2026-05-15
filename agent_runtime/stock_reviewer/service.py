"""Stock reviewer service wrappers for final candidate auditing."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple

import akshare as ak
import numpy as np
import pandas as pd

from agent_runtime.analysis_logging import log_reasoning_event, record_error_event, resolve_analysis_date, ProcessContext, ProcessComplianceError
from agent_runtime.config_loader import THRESHOLDS
from analysis.trading_calendar import get_previous_trade_day
from analysis.ultimate_strategy import MacroFilter, RiskAuditor, StockCandidate

# trading/ 目录已移除（AGENTS.md 禁止引用），保留内联 fallback
class _RiskControllerFallback:
    def __init__(self) -> None:
        self._last_audit: Optional[Dict[str, Any]] = None

    def audit_candidate(self, code: str, technical: Dict[str, Any], analysis: Dict[str, Any]) -> Dict[str, Any]:
        """基于项目已有阈值常量的 fallback 风控检查。"""
        _r = THRESHOLDS["reviewer"]
        _f = THRESHOLDS["fundamental"]
        _risk = THRESHOLDS["risk"]
        current_price = float(technical.get("current_price", 0))
        ma20 = float(technical.get("ma20", 9999))
        cum_20d = float(technical.get("cum_20d", 0))
        launch_days = int(technical.get("launch_days", 0))
        pe = float(analysis.get("valuation", {}).get("pe", 0))
        debt_ratio = float(analysis.get("quality", {}).get("debt_ratio", 0))

        stop_loss_immediate = current_price > 0 and current_price <= ma20 * _risk["stop_loss_ma20_ratio"]
        overheat_warning = cum_20d > _r["gain_20d_soft_threshold"] * 100 or launch_days >= _r["launch_days_soft"]
        fundamental_risk = pe > _r["pe_hard_limit"] or debt_ratio > _f["debt_ratio"]["max"] * 100

        # 仓位建议综合判断
        if stop_loss_immediate or fundamental_risk:
            suggested_position = "avoid"
        elif overheat_warning:
            suggested_position = "half"
        else:
            suggested_position = "full"

        result: Dict[str, Any] = {
            "code": code,
            "stop_loss_immediate": stop_loss_immediate,
            "overheat_warning": overheat_warning,
            "fundamental_risk": fundamental_risk,
            "suggested_position": suggested_position,
            "details": {
                "current_price": current_price,
                "ma20": ma20,
                "cum_20d": cum_20d,
                "launch_days": launch_days,
                "pe": pe,
                "debt_ratio": debt_ratio,
            },
        }
        self._last_audit = result
        return result

    def get_risk_summary(self) -> Dict[str, Any]:
        if self._last_audit is not None:
            return {"source": "fallback", "last_audit": self._last_audit}
        return {"source": "fallback", "notes": ["trading/risk_control.py 已移除，返回降级摘要"]}


risk_controller = _RiskControllerFallback()

# === 历史行情参数 ===
PRICE_HISTORY_DAYS = THRESHOLDS["reviewer"]["price_history_days"]
NEWS_TITLE_LIMIT = THRESHOLDS["reviewer"]["news_title_limit"]

# === 硬性淘汰与软性降级阈值 ===
DROP_LIMIT_PCT = THRESHOLDS["reviewer"]["drop_limit_pct"]
GAIN_20D_SOFT_THRESHOLD = THRESHOLDS["reviewer"]["gain_20d_soft_threshold"]
TURNOVER_WARN_THRESHOLD = THRESHOLDS["reviewer"]["turnover_warn"]
MARGIN_TREND_WARN_THRESHOLD = THRESHOLDS["reviewer"]["margin_trend_warn"]

# === 波动率参数 ===
VOLATILITY_SIGMA_MULTIPLIER = THRESHOLDS["reviewer"]["volatility_sigma_multiplier"]
VOLATILITY_DAYS = 10

# === 频率控制 ===
API_RATE_LIMIT_SLEEP = THRESHOLDS["api"]["rate_limit_sleep"]


HARD_NEWS_KEYWORDS = [
    "立案调查",
    "退市",
    "债务违约",
    "业绩大幅下滑",
    "财务造假",
    "实控人减持",
    "实控人质押",
    "实控人失联",
    "实控人被立案",
    "行政处罚",
]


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


def _coerce_candidate(item: Any) -> Tuple[Optional[StockCandidate], Dict[str, Any]]:
    if isinstance(item, StockCandidate):
        return item, {}
    if not isinstance(item, dict):
        return None, {}

    raw = item.get("candidate", item)
    if isinstance(raw, StockCandidate):
        return raw, item
    if not isinstance(raw, dict):
        return None, item

    try:
        candidate = StockCandidate(
            code=str(raw.get("code")),
            name=str(raw.get("name", raw.get("code", "unknown"))),
            track=str(raw.get("track", item.get("track", "A"))),
            composite_score=float(raw.get("composite_score", 0.0)),
            tech_score=float(raw.get("tech_score", 0.0)),
            fundamental_score=float(raw.get("fundamental_score", 0.0)),
            cycle_score=float(raw.get("cycle_score", 0.0)),
            narrative_score=float(raw.get("narrative_score", 0.0)),
            entry_price=float(raw.get("entry_price", 0.0)),
            stop_loss_price=float(raw.get("stop_loss_price", 0.0)),
            take_profit_price=float(raw.get("take_profit_price", 0.0)),
            reason=str(raw.get("reason", "")),
        )
        return candidate, item
    except Exception:
        return None, item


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
            service="stock_reviewer",
            stage="_load_price_history",
            error=exc,
            error_key="stock_reviewer.price_history_fetch_failed",
            context={"code": code, "days": days},
            impact="阶段1与V4快照缺失，该候选仅能按缺数逻辑处理。",
            workflow_fix="历史行情获取失败时保留缺数标记，不默认通过，不让单股历史行情错误中断整轮审核。",
        )
        # 尝试 browser_scraper 降级
        try:
            from agent_runtime.browser_scraper import fetch_stock_history_playwright
            hist = fetch_stock_history_playwright(code, days=days)
            if hist is not None and not hist.empty:
                return hist
        except Exception:
            pass
        return pd.DataFrame()
    return hist if hist is not None else pd.DataFrame()


def _load_news_titles(code: str, limit: int = NEWS_TITLE_LIMIT) -> List[str]:
    try:
        news_df = ak.stock_news_em(symbol=code)
    except Exception as exc:
        record_error_event(
            service="stock_reviewer",
            stage="_load_news_titles",
            error=exc,
            error_key="stock_reviewer.news_fetch_failed",
            context={"code": code, "limit": limit},
            impact="新闻标题缺失，催化剂与风险核验需标记为人工确认。",
            workflow_fix="新闻接口失败时统一标记为数据缺失与催化剂不明，不默认通过。",
        )
        # 尝试 browser_scraper 降级
        try:
            from agent_runtime.browser_scraper import fetch_stock_news_playwright
            titles = fetch_stock_news_playwright(code, limit=limit)
            if titles:
                return titles
        except Exception:
            pass
        return []
    if news_df is None or news_df.empty:
        return []
    title_col = _match_column(news_df, ["标题"]) or _match_column(news_df, ["title"])
    if title_col is None:
        return []
    return [str(value) for value in news_df.head(limit)[title_col].tolist()]


def _load_fund_flow_5d(code: str) -> Optional[List[float]]:
    market = "sh" if code.startswith("6") else "sz"
    try:
        flow_df = ak.stock_individual_fund_flow(stock=code, market=market)
    except Exception as exc:
        record_error_event(
            service="stock_reviewer",
            stage="_load_fund_flow_5d",
            error=exc,
            error_key="stock_reviewer.fund_flow_fetch_failed",
            context={"code": code, "market": market},
            impact="主力资金序列缺失，H4 与资金面审核只能降级处理。",
            workflow_fix="资金流接口失败时保留资金缺失标记，不默认通过，不重复在同一轮审核里强行重试。",
        )
        return None
    if flow_df is None or flow_df.empty or len(flow_df) < 5:
        return None
    main_col = _match_column(flow_df, ["主力", "净"])
    if main_col is None:
        return None
    return pd.to_numeric(flow_df.tail(5)[main_col], errors="coerce").fillna(0.0).tolist()


def _load_margin_trend(code: str, days: int = 5) -> Optional[int]:
    balances: List[float] = []
    checked: set[str] = set()
    for offset in range(1, days + 8):
        trade_day = get_previous_trade_day(date.today() - timedelta(days=offset))
        if trade_day is None:
            continue
        trade_day_str = trade_day.strftime("%Y%m%d")
        if trade_day_str in checked:
            continue
        checked.add(trade_day_str)

        try:
            detail_df = ak.stock_margin_detail_sse(date=trade_day_str) if code.startswith("6") else ak.stock_margin_detail_szse(date=trade_day_str)
        except Exception:
            continue

        if detail_df is None or detail_df.empty:
            continue

        code_col = _match_column(detail_df, ["证券", "代码"]) or _match_column(detail_df, ["代码"])
        balance_col = _match_column(detail_df, ["融资余额"])
        if code_col is None or balance_col is None:
            continue

        row = detail_df[detail_df[code_col].astype(str).str.zfill(6) == code]
        if row.empty:
            continue
        balances.append(_safe_float(row.iloc[0][balance_col], 0.0))
        if len(balances) >= days:
            break

    if len(balances) < 2:
        return None
    trend = 0
    for previous, current in zip(balances[1:], balances[:-1]):
        if current < previous:
            trend -= 1
        elif current > previous:
            trend += 1
    return trend


def _build_stage1_snapshot(candidate: StockCandidate, meta: Dict[str, Any]) -> Dict[str, Any]:
    name = candidate.name or meta.get("name", candidate.code)
    flags: List[str] = []
    soft_flags: List[str] = []
    data_gaps: List[Dict[str, Any]] = []
    hist = _load_price_history(candidate.code)

    if hist is None or hist.empty:
        data_gaps.append({"field": "price_history", "code": candidate.code, "reason": "价格历史获取失败"})

    if "ST" in name or "*" in name:
        flags.append("H1")

    gain_20d = _safe_float(meta.get("gain_20d"), 0.0)
    # 兼容百分比与小数两种入参形式
    if gain_20d > 1.0:
        gain_20d = gain_20d / 100.0
    turnover_today = _safe_float(meta.get("turnover_today"), 0.0)

    if hist is not None and not hist.empty:
        pct_col = _match_column(hist, ["涨跌", "幅"]) or "涨跌幅"
        turnover_col = _match_column(hist, ["换手"]) or "换手率"
        close_col = _match_column(hist, ["收盘"]) or "收盘"
        recent_5 = pd.to_numeric(hist.tail(5)[pct_col], errors="coerce").fillna(0.0)
        if any(value <= DROP_LIMIT_PCT for value in recent_5.tolist()):
            flags.append("H2")

        if len(hist) >= 20:
            closes = pd.to_numeric(hist[close_col], errors="coerce").dropna().values
            if len(closes) >= 20:
                gain_20d = float(closes[-1] / closes[-20] - 1)
                ma5 = pd.Series(closes).rolling(5).mean()
                ma20 = pd.Series(closes).rolling(20).mean()
                recent_cross = (ma5 - ma20).tail(4)
                if len(recent_cross) >= 2 and recent_cross.iloc[-1] < 0 <= recent_cross.iloc[-2]:
                    soft_flags.append("S4")

        if turnover_col in hist.columns:
            turnover_today = _safe_float(hist.iloc[-1][turnover_col], turnover_today)

    news_titles = _load_news_titles(candidate.code)
    if not news_titles:
        data_gaps.append({"field": "news", "code": candidate.code, "reason": "新闻获取失败"})
    news_text = "\n".join(news_titles)
    if any(keyword in news_text for keyword in HARD_NEWS_KEYWORDS):
        flags.append("H3")

    fund_flow_5d = meta.get("fund_flow_5d")
    if isinstance(fund_flow_5d, (int, float)):
        # 输入为净流入汇总值而非序列，不触发 H4 但保留用于记录
        fund_flow_5d = [float(fund_flow_5d)]
    elif fund_flow_5d is None:
        fund_flow_5d = _load_fund_flow_5d(candidate.code)
    if fund_flow_5d is None:
        data_gaps.append({"field": "fund_flow", "code": candidate.code, "reason": "资金流获取失败"})
    if fund_flow_5d and len(fund_flow_5d) >= 5:
        negative_count = sum(value < 0 for value in fund_flow_5d)
        # 加速流出：最后一天流出量比倒数第二天更大（更负），且倒数第二天本身已经是流出
        last_accelerating = fund_flow_5d[-1] < fund_flow_5d[-2] and fund_flow_5d[-2] < 0
        if negative_count >= 4 and last_accelerating:
            flags.append("H4")

    if gain_20d > GAIN_20D_SOFT_THRESHOLD:
        soft_flags.append("S1")
    if turnover_today > TURNOVER_WARN_THRESHOLD:
        soft_flags.append("S2")

    margin_trend_value: Optional[int] = None
    raw_margin_trend = meta.get("margin_trend")
    if raw_margin_trend is not None:
        try:
            val = int(raw_margin_trend)
            #  Sanity check: 融资余额趋势应为较小整数，若过大则视为余额原始值而非趋势
            if -100 <= val <= 100:
                margin_trend_value = val
        except (ValueError, TypeError):
            pass
    # Fix: guard against None passed to int()
    if margin_trend_value is None:
        margin_trend_value = _load_margin_trend(candidate.code)
    if margin_trend_value is None:
        data_gaps.append({"field": "margin_trend", "code": candidate.code, "reason": "融资余额趋势获取失败"})
    margin_trend = margin_trend_value if margin_trend_value is not None else 0
    if margin_trend <= MARGIN_TREND_WARN_THRESHOLD:
        soft_flags.append("S3")

    return {
        "hard_fail": bool(flags),
        "hard_flags": flags,
        "soft_flags": sorted(set(soft_flags)),
        "news_titles": news_titles,
        "news_text": news_text,
        "fund_flow_5d": fund_flow_5d,
        "gain_20d": round(gain_20d, 4),
        "turnover_today": round(turnover_today, 2),
        "margin_trend": margin_trend,
        "hist": hist,
        "data_gaps": data_gaps,
    }


def run_stage1_checks(candidates: Iterable[Any]) -> Dict[str, Dict[str, Any]]:
    results: Dict[str, Dict[str, Any]] = {}
    for item in candidates:
        candidate, meta = _coerce_candidate(item)
        if candidate is None:
            continue
        results[candidate.code] = _build_stage1_snapshot(candidate, meta)
    return results


def build_v4_snapshot(candidate: StockCandidate, hist: pd.DataFrame, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if hist is not None and not hist.empty and len(hist) >= 10:
        close_col = _match_column(hist, ["收盘"]) or "收盘"
        closes = pd.to_numeric(hist[close_col], errors="coerce").dropna().values
        if len(closes) >= 10:
            current = float(closes[-1])
            ma20 = float(np.mean(closes[-20:])) if len(closes) >= 20 else float(np.mean(closes))
            pct_arr = pd.Series(closes).pct_change().dropna() * 100
            sigma = float(pct_arr.tail(20).std()) if len(pct_arr) >= 20 else float(pct_arr.std())
            upside = current * (1 + sigma * VOLATILITY_SIGMA_MULTIPLIER / 100 * VOLATILITY_DAYS ** 0.5)
            downside = current * (1 - sigma * VOLATILITY_SIGMA_MULTIPLIER / 100 * VOLATILITY_DAYS ** 0.5)
            reward = (upside - current) / current * 100
            risk = (current - downside) / current * 100
            rr = reward / risk if risk > 0 else 0.0
            return {
                "ma20": round(ma20, 2),
                "target_range_10d": [round(downside, 2), round(upside, 2)],
                "reward_pct": round(reward, 2),
                "risk_pct": round(risk, 2),
                "rr": round(rr, 2),
                "odds": round(rr, 2),
                "falsification": f"收盘跌破 MA20={ma20:.2f} 且次日无法收复",
            }

    # Fallback: 基于候选 meta 数据构建 synthetic V4 快照
    if meta is not None:
        current = _safe_float(meta.get("current_price"), candidate.entry_price)
        ma20 = _safe_float(meta.get("ma20"), candidate.stop_loss_price)
        stop_loss = _safe_float(meta.get("stop_loss"), candidate.stop_loss_price)
        take_profit = _safe_float(meta.get("take_profit"), candidate.take_profit_price)
        if current > 0 and stop_loss > 0 and take_profit > 0:
            risk = (current - stop_loss) / current * 100
            reward = (take_profit - current) / current * 100
            rr = reward / risk if risk > 0 else 0.0
            # 估算 10 日目标区间
            vol_factor = 1.0
            downside = current * (1 - risk / 100 * vol_factor)
            upside = current * (1 + reward / 100 * vol_factor)
            return {
                "ma20": round(ma20, 2),
                "target_range_10d": [round(downside, 2), round(upside, 2)],
                "reward_pct": round(reward, 2),
                "risk_pct": round(risk, 2),
                "rr": round(rr, 2),
                "odds": round(rr, 2),
                "falsification": f"收盘跌破 MA20={ma20:.2f} 且次日无法收复",
                "data_source": "fallback_meta",
            }
    return {}


def review_candidates(candidates: Iterable[Any], alpha: Optional[float] = None, analysis_date: Optional[str] = None, context: Optional[ProcessContext] = None) -> Dict[str, Any]:
    import time
    time.sleep(API_RATE_LIMIT_SLEEP)  # 频率控制
    if context is None:
        raise ProcessComplianceError(
            "review_candidates 必须传入 ProcessContext。"
            "请在使用前创建 ProcessContext(analysis_date=..., task_name='stock_reviewer') 并传入。"
        )

    auditor = RiskAuditor()
    macro_alpha = alpha if alpha is not None else MacroFilter().analyze().alpha
    resolved_date = resolve_analysis_date(analysis_date)
    candidate_items = list(candidates)
    context.log_trace(
        service="stock_reviewer",
        stage="run_started",
        payload={
            "candidate_count": len(candidate_items),
            "alpha": macro_alpha,
        },
    )
    stage1_results = run_stage1_checks(candidate_items)

    decisions: List[Dict[str, Any]] = []
    for item in candidate_items:
        candidate, meta = _coerce_candidate(item)
        if candidate is None:
            record_error_event(
                service="stock_reviewer",
                stage="_coerce_candidate",
                error=ValueError("候选结构不合法，无法进入审核。"),
                analysis_date=resolved_date,
                error_key="stock_reviewer.invalid_candidate_payload",
                context={"item_preview": str(item)[:200]},
                impact="该候选已被丢弃，无法进入审核。",
                workflow_fix="候选结构不合法时直接丢弃，并回到上游修正 candidate schema。",
            )
            continue

        stage1 = stage1_results.get(candidate.code, {})
        if stage1.get("hard_fail"):
            decision_payload = {
                "code": candidate.code,
                "name": candidate.name,
                "track": candidate.track,
                "action": "sell",
                "alpha": macro_alpha,
                "beta": 0.0,
                "gamma": 1.0,
                "final_position_pct": 0.0,
                "stop_loss_price": candidate.stop_loss_price,
                "take_profit_price": candidate.take_profit_price,
                "hard_flags": stage1.get("hard_flags", []),
                "soft_flags": stage1.get("soft_flags", []),
                "passed": False,
            }
            decisions.append(
                {
                    "candidate": asdict(candidate),
                    "stage1": stage1,
                    "stage2": {},
                    "decision": decision_payload,
                }
            )
            log_reasoning_event(
                service="stock_reviewer",
                stage="candidate_rejected_stage1",
                analysis_date=resolved_date,
                payload={
                    "code": candidate.code,
                    "name": candidate.name,
                    "track": candidate.track,
                    "hard_flags": stage1.get("hard_flags", []),
                    "soft_flags": stage1.get("soft_flags", []),
                    "gain_20d": stage1.get("gain_20d"),
                    "turnover_today": stage1.get("turnover_today"),
                    "margin_trend": stage1.get("margin_trend"),
                    "final_action": "淘汰",
                },
            )
            continue

        try:
            _mt_raw = meta.get("margin_trend")
            _mt = stage1.get("margin_trend")
            if _mt is None:
                try:
                    _mt = int(_mt_raw) if _mt_raw is not None else 0
                except (ValueError, TypeError):
                    _mt = 0
            decision = auditor.audit(
                candidate=candidate,
                alpha=macro_alpha,
                news_text=stage1.get("news_text", str(meta.get("news_text", ""))),
                fund_flow_5d=stage1.get("fund_flow_5d"),
                gain_20d=stage1.get("gain_20d", _safe_float(meta.get("gain_20d"), 0.0)),
                turnover_today=stage1.get("turnover_today", _safe_float(meta.get("turnover_today"), 0.0)),
                margin_trend=_mt,
            )
            if stage1.get("soft_flags"):
                decision.soft_flags = sorted(set(decision.soft_flags + stage1["soft_flags"]))

            stage2 = build_v4_snapshot(candidate, stage1.get("hist", pd.DataFrame()), meta)
            decision_payload = asdict(decision)
            decisions.append(
                {
                    "candidate": asdict(candidate),
                    "stage1": stage1,
                    "stage2": stage2,
                    "decision": decision_payload,
                }
            )
            log_reasoning_event(
                service="stock_reviewer",
                stage="candidate_reviewed",
                analysis_date=resolved_date,
                payload={
                    "code": candidate.code,
                    "name": candidate.name,
                    "track": candidate.track,
                    "stage1": {
                        "hard_flags": stage1.get("hard_flags", []),
                        "soft_flags": stage1.get("soft_flags", []),
                        "gain_20d": stage1.get("gain_20d"),
                        "turnover_today": stage1.get("turnover_today"),
                        "margin_trend": stage1.get("margin_trend"),
                    },
                    "stage2": {
                        "rr": stage2.get("rr"),
                        "ma20": stage2.get("ma20"),
                        "falsification": stage2.get("falsification"),
                    },
                    "decision": {
                        "action": decision_payload.get("action"),
                        "passed": decision_payload.get("passed"),
                        "final_position_pct": decision_payload.get("final_position_pct"),
                        "soft_flags": decision_payload.get("soft_flags", []),
                        "hard_flags": decision_payload.get("hard_flags", []),
                    },
                },
            )
        except Exception as exc:
            record_error_event(
                service="stock_reviewer",
                stage="review_candidates",
                error=exc,
                analysis_date=resolved_date,
                error_key="stock_reviewer.candidate_review_failed",
                context={"code": candidate.code, "name": candidate.name, "track": candidate.track},
                impact="该候选审核失败，已跳过。",
                workflow_fix="单股审核失败时记录错误并跳过，不中断整轮审核。",
            )

    passed_count = sum(1 for item in decisions if item["decision"].get("passed"))
    eliminated_count = sum(1 for item in decisions if item["decision"].get("final_position_pct", 0.0) == 0.0)
    context.log_trace(
        service="stock_reviewer",
        stage="run_finished",
        payload={
            "reviewed_count": len(decisions),
            "passed_count": passed_count,
            "eliminated_count": eliminated_count,
            "reviewed_codes": [item["candidate"]["code"] for item in decisions],
        },
    )

    # 强制落盘：将审核结果写入统一产物文件
    import json as _json
    eliminated = [
        {
            "code": d["candidate"]["code"],
            "name": d["candidate"]["name"],
            "decision": {
                "hard_flags": d["decision"].get("hard_flags", []),
                "soft_flags": d["decision"].get("soft_flags", []),
                "reason": ",".join(d["decision"].get("hard_flags", []) + d["decision"].get("soft_flags", [])),
            },
        }
        for d in decisions
        if not d["decision"].get("passed")
    ]
    all_data_gaps: List[Dict[str, Any]] = []
    for stage1 in stage1_results.values():
        all_data_gaps.extend(stage1.get("data_gaps", []))
    context.write_product(
        f"review_{resolved_date}.json",
        _json.dumps({
            "analysis_date": resolved_date,
            "agent": "stock_reviewer",
            "stage": "reviewer",
            "decisions": decisions,
            "eliminated": eliminated,
            "data_gaps": all_data_gaps,
        }, ensure_ascii=False, default=str),
    )
    context.register_stage(
        "reviewer",
        {"decisions_count": len(decisions), "passed_count": passed_count, "eliminated_count": eliminated_count},
    )
    context.finalize()

    return {
        "alpha": macro_alpha,
        "risk_summary": risk_controller.get_risk_summary(),
        "decisions": decisions,
    }


if __name__ == "__main__":
    import json
    from agent_runtime.stock_picker.service import pick_stock_candidates

    _ctx = ProcessContext(analysis_date="2026-05-08", task_name="reviewer_test")
    picks = pick_stock_candidates(sectors=["半导体", "电池"], context=_ctx)
    print(json.dumps(review_candidates(picks, context=_ctx), ensure_ascii=False, indent=2, default=str))

