"""Ultimate strategy engine (clean runtime version)."""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import re
import time

import akshare as ak
import numpy as np
import pandas as pd
import requests

from analysis.trading_calendar import get_previous_trade_day

try:
    import tushare as ts
except Exception:
    ts = None


@dataclass
class MoneyType:
    VALUE: str = "value"
    EMOTION: str = "emotion"
    ETF: str = "etf"


@dataclass
class MacroResult:
    alpha: float
    macro_score: float
    liquidity_signals: int
    emotion_stage: str
    emotion_multiplier: float
    bullish_prob: float
    details: Dict = field(default_factory=dict)


@dataclass
class IndustryResult:
    passed: bool
    phase: str
    phase_score: float
    sector_momentum_ok: bool
    sector_name: str = ""
    reason: str = ""


@dataclass
class StockCandidate:
    code: str
    name: str
    track: str
    composite_score: float
    tech_score: float
    fundamental_score: float
    cycle_score: float
    narrative_score: float
    entry_price: float
    stop_loss_price: float
    take_profit_price: float
    reason: str = ""


@dataclass
class FinalDecision:
    code: str
    name: str
    track: str
    action: str
    alpha: float
    beta: float
    gamma: float
    final_position_pct: float
    stop_loss_price: float
    take_profit_price: float
    hard_flags: List[str] = field(default_factory=list)
    soft_flags: List[str] = field(default_factory=list)
    passed: bool = True


class MacroFilter:
    EMOTION_STAGES = {
        "ice": 1.00,
        "stabilize": 1.00,
        "soft": 0.85,
        "hot": 0.90,
        "overheat": 0.60,
        "ebb": 0.40,
    }

    @staticmethod
    def _to_float(v, default=0.0) -> float:
        if v is None:
            return default
        if isinstance(v, (int, float, np.number)):
            return float(v)
        s = str(v).replace("%", "").replace("--", "").strip()
        return float(s) if s else default

    def _emotion_stage(self, zt: int, dt: int, vol_ratio: float) -> str:
        if zt == 0 and dt == 0:
            return "ice"
        ratio = dt / (zt + 1e-6)
        if zt > 150 and ratio < 0.3:
            return "overheat"
        if zt > 100:
            return "hot"
        if ratio > 2.5:
            return "ebb"
        if vol_ratio < 0.5:
            return "ice"
        if zt > 60:
            return "soft"
        return "stabilize"

    def _load_tushare_token(self) -> Optional[str]:
        token_file = Path(__file__).resolve().parents[1] / '.github' / 'APIToken.md'
        if not token_file.exists():
            return None
        try:
            content = token_file.read_text(encoding='utf-8', errors='ignore')
            m = re.search(r'Tushare\s*:\s*([A-Za-z0-9]+)', content)
            return m.group(1).strip() if m else None
        except Exception:
            return None

    def _resolve_limit_stats_trade_day(self, now: Optional[datetime] = None) -> date:
        current_dt = now or datetime.now()
        current_day = current_dt.date()
        if current_dt.hour < 15:
            previous_trade_day = get_previous_trade_day(current_day, include_current=False)
            return previous_trade_day or current_day
        previous_trade_day = get_previous_trade_day(current_day, include_current=True)
        return previous_trade_day or current_day

    def _fetch_limit_pool_stats(self, trade_day: Optional[date] = None) -> Dict[str, Optional[object]]:
        target_day = trade_day or self._resolve_limit_stats_trade_day()
        target_day_str = target_day.strftime("%Y%m%d")
        stats: Dict[str, Optional[object]] = {
            "requested_trade_date": target_day_str,
            "actual_trade_date": None,
            "sealed_zt_count": None,
            "sealed_dt_count": None,
            "zt_count": None,
            "dt_count": None,
            "limit_stats_source": "eastmoney_topic_pool",
            "limit_stats_metric": "current_sealed_limit_up_down_counts",
            "limit_stats_note": "Current sealed limit counts; do not present them as full-market recap counts without cross-checking.",
        }
        try:
            zt_response = requests.get(
                "https://push2ex.eastmoney.com/getTopicZTPool",
                params={
                    "ut": "7eea3edcaed734bea9cbfc24409ed989",
                    "dpt": "wz.ztzt",
                    "Pageindex": "0",
                    "pagesize": "10000",
                    "sort": "fbt:asc",
                    "date": target_day_str,
                },
                timeout=15,
            )
            dt_response = requests.get(
                "https://push2ex.eastmoney.com/getTopicDTPool",
                params={
                    "ut": "7eea3edcaed734bea9cbfc24409ed989",
                    "dpt": "wz.ztzt",
                    "Pageindex": "0",
                    "pagesize": "10000",
                    "sort": "fund:asc",
                    "date": target_day_str,
                },
                timeout=15,
            )
            zt_response.raise_for_status()
            dt_response.raise_for_status()

            zt_data = zt_response.json().get("data") or {}
            dt_data = dt_response.json().get("data") or {}
            zt_qdate = zt_data.get("qdate")
            dt_qdate = dt_data.get("qdate")
            actual_trade_date = str(zt_qdate or dt_qdate) if (zt_qdate or dt_qdate) else None

            stats["actual_trade_date"] = actual_trade_date
            stats["sealed_zt_count"] = len(zt_data.get("pool") or [])
            stats["sealed_dt_count"] = len(dt_data.get("pool") or [])

            if zt_qdate and dt_qdate and zt_qdate != dt_qdate:
                stats["limit_stats_note"] = "Up-limit and down-limit pools returned different qdate values; do not publish them as one market-wide figure."
            elif actual_trade_date and actual_trade_date != target_day_str:
                stats["limit_stats_note"] = (
                    f"Requested {target_day_str} but Eastmoney returned sealed-limit data for {actual_trade_date}; "
                    "do not treat it as the requested day's recap count."
                )
        except Exception as exc:
            stats["error"] = str(exc)
        return stats

    def _get_realtime_sh_index(self) -> Tuple[Optional[float], Optional[float], str]:
        for _ in range(3):
            try:
                idx_spot = ak.stock_zh_index_spot_em()
                sh = idx_spot[idx_spot['代码'] == '000001']
                if len(sh) > 0:
                    return float(sh.iloc[0]['最新价']), float(sh.iloc[0]['涨跌幅']), 'akshare_spot_em'
            except Exception:
                time.sleep(0.8)

        if ts is not None:
            token = self._load_tushare_token()
            if token:
                try:
                    if hasattr(ts, 'realtime_quote'):
                        qdf = ts.realtime_quote(ts_code='000001.SH')
                        if qdf is not None and len(qdf) > 0:
                            price = self._to_float(qdf.iloc[0].get('PRICE'), 0.0)
                            pre_close = self._to_float(qdf.iloc[0].get('PRE_CLOSE'), 0.0)
                            pct = ((price / pre_close - 1) * 100) if pre_close > 0 else None
                            return (price if price > 0 else None), pct, 'tushare_realtime_quote'
                except Exception:
                    pass

                try:
                    ts.set_token(token)
                    pro = ts.pro_api(token)
                    idf = pro.index_daily(ts_code='000001.SH', limit=2)
                    if idf is not None and len(idf) >= 1:
                        idf = idf.sort_values('trade_date')
                        close = self._to_float(idf.iloc[-1].get('close'), 0.0)
                        if len(idf) >= 2:
                            pre_close = self._to_float(idf.iloc[-2].get('close'), 0.0)
                            pct = ((close / pre_close - 1) * 100) if pre_close > 0 else None
                        else:
                            pct = None
                        return (close if close > 0 else None), pct, 'tushare_index_daily'
                except Exception:
                    pass

        return None, None, 'none'

    def analyze(self) -> MacroResult:
        details: Dict = {}
        signals = 0.0

        # Signal 1: M2 and PPI
        try:
            m2 = ak.macro_china_m2_yearly()
            m2.columns = [str(c).strip() for c in m2.columns]
            m2_now = self._to_float(m2.iloc[-1]["今值"], 0.0)
            m2_prev = self._to_float(m2.iloc[-2]["今值"], 0.0)
            details["m2_growth"] = m2_now
            if m2_now > m2_prev:
                signals += 0.5
        except Exception:
            details["m2_growth"] = None

        try:
            ppi = ak.macro_china_ppi_yearly()
            ppi.columns = [str(c).strip() for c in ppi.columns]
            ppi_now = self._to_float(ppi.iloc[-1]["今值"], -5.0)
            details["ppi"] = ppi_now
            if ppi_now > -2:
                signals += 0.5
        except Exception:
            details["ppi"] = None

        # Signal 2: realtime index + volume compression from daily history
        try:
            sh_price, sh_pct, src = self._get_realtime_sh_index()
            details["sh_index_realtime"] = sh_price
            details["sh_index_pct"] = sh_pct
            details["index_data_source"] = src
            details["index_data_note"] = "盘后分析应优先交叉验证收盘值，避免把快照或盘中值直接当最终收盘。"

            sh_daily = ak.stock_zh_index_daily(symbol="sh000001").tail(20)
            vol_recent = float(sh_daily["volume"].tail(5).mean())
            vol_hist = float(sh_daily["volume"].mean())
            vol_ratio = vol_recent / (vol_hist + 1e-9)
            details["vol_ratio"] = round(vol_ratio, 2)
            if vol_recent < vol_hist * 0.5:
                signals += 1
        except Exception:
            details["sh_index_realtime"] = None
            details["sh_index_pct"] = None
            details["index_data_source"] = "none"
            details["vol_ratio"] = 1.0

        # Signal 3: margin summary (record only)
        try:
            total_margin = 0.0
            financing_trade_date = None
            today = date.today()
            for d in range(1, 8):
                ds = (today - timedelta(days=d)).strftime("%Y%m%d")
                try:
                    sse = ak.stock_margin_detail_sse(date=ds)
                    if len(sse) > 0:
                        financing_trade_date = ds
                        total_margin += float(sse["融资余额"].sum()) / 1e8
                        try:
                            sz = ak.stock_margin_detail_szse(date=ds)
                            cols = [c for c in sz.columns if "融资余额" in c]
                            if cols:
                                total_margin += float(sz[cols[0]].sum()) / 1e8
                        except Exception:
                            pass
                        break
                except Exception:
                    continue
            details["margin_total_bn"] = round(total_margin, 1)
            details["financing_balance_bn"] = round(total_margin, 1)
            details["financing_balance_trade_date"] = financing_trade_date
            details["financing_balance_scope"] = "sse_szse_financing_balance_only"
            details["financing_balance_note"] = "该值为上交所+深交所融资余额合计，不含融券余额；不可直接表述为两融余额。"
        except Exception:
            details["margin_total_bn"] = None
            details["financing_balance_bn"] = None
            details["financing_balance_trade_date"] = None
            details["financing_balance_scope"] = None
            details["financing_balance_note"] = "融资余额获取失败。若仅拿到融资余额，不得表述为两融余额。"

        # Signal 4: limit up/down ratio
        zt_count, dt_count = 0, 0
        try:
            limit_stats = self._fetch_limit_pool_stats()
            zt_count = int(limit_stats.get("sealed_zt_count") or 0)
            dt_count = int(limit_stats.get("sealed_dt_count") or 0)
            details["sealed_zt_count"] = zt_count
            details["sealed_dt_count"] = dt_count
            details["zt_count"] = None
            details["dt_count"] = None
            details["limit_stats_source"] = limit_stats.get("limit_stats_source")
            details["limit_stats_metric"] = limit_stats.get("limit_stats_metric")
            details["limit_stats_requested_trade_date"] = limit_stats.get("requested_trade_date")
            details["limit_stats_actual_trade_date"] = limit_stats.get("actual_trade_date")
            details["limit_stats_note"] = limit_stats.get("limit_stats_note")
            details["limit_stats_publishable"] = False
            if limit_stats.get("error"):
                details["limit_stats_error"] = limit_stats.get("error")
            if dt_count / (zt_count + 1e-6) > 3 and dt_count > 20:
                signals += 1
        except Exception:
            details["sealed_zt_count"] = None
            details["sealed_dt_count"] = None
            details["zt_count"] = None
            details["dt_count"] = None
            details["limit_stats_publishable"] = False

        vol_ratio = float(details.get("vol_ratio") or 1.0)
        stage = self._emotion_stage(zt_count, dt_count, vol_ratio)
        mult = self.EMOTION_STAGES.get(stage, 1.0)

        if signals >= 3:
            base_alpha = 0.8
        elif signals >= 1:
            base_alpha = 0.5
        else:
            base_alpha = 0.3

        alpha = max(0.2, min(0.9, base_alpha * mult))
        bullish = min(0.85, signals / 6 * 0.8 + (0.1 if stage in ("ice", "stabilize") else 0.0))

        return MacroResult(
            alpha=round(alpha, 2),
            macro_score=round(signals / 6 * 100, 1),
            liquidity_signals=int(signals),
            emotion_stage=stage,
            emotion_multiplier=mult,
            bullish_prob=round(bullish, 2),
            details=details,
        )


class IndustryGate:
    def check(self, sector_name: str, price_series: pd.Series, etf_series: Optional[pd.Series] = None) -> IndustryResult:
        if price_series is None or len(price_series) < 60:
            return IndustryResult(True, "unknown", 50.0, True, sector_name, "insufficient data")

        arr = price_series.values.astype(float)
        pct = (arr[-1] - arr.min()) / (arr.max() - arr.min() + 1e-9)
        ma60 = np.mean(arr[-60:])
        ma60_prev = np.mean(arr[-70:-10])
        slope = (ma60 - ma60_prev) / (ma60_prev + 1e-9)
        high_52w = np.max(arr[-252:]) if len(arr) >= 252 else np.max(arr)
        dd = (arr[-1] - high_52w) / (high_52w + 1e-9)

        score = (1 - pct) * 35 + max(0, min(100, -slope * 500 + 50)) * 0.25 + min(100, abs(dd) * 200) * 0.20 + 50 * 0.20
        score = float(round(score, 1))

        if score <= 35:
            phase = "recession"
        elif score <= 55:
            phase = "boom"
        elif score <= 75:
            phase = "recovery"
        else:
            phase = "bottom"

        return IndustryResult(phase != "recession", phase, score, True, sector_name, phase)


class StockSelector:
    A_WEIGHTS = {"tech": 0.30, "fundamental": 0.35, "cycle": 0.20, "narrative": 0.15}

    def _tech_gate_a(self, price_df: pd.DataFrame) -> Tuple[float, bool]:
        close = price_df["close"].values.astype(float)
        vol = price_df["volume"].values.astype(float)
        if len(close) < 60:
            return 50.0, True
        ma20 = close[-20:].mean()
        ma20_prev = close[-25:-5].mean()
        ma60 = close[-60:].mean()
        gain = (close[-1] - close[-2]) / (close[-2] + 1e-9) * 100
        ok = (ma20 > ma20_prev) and (close[-1] > ma60) and (-1 <= gain <= 4)
        vscore = 70 if vol[-1] > vol[-20:].mean() else 50
        sscore = min(100, max(0, 50 + ((ma20 - ma20_prev) / (ma20_prev + 1e-9) * 50)))
        return round(vscore * 0.4 + sscore * 0.6, 1), ok

    def _fundamental_gate(self, pe, pb, debt_ratio, cf_ratio) -> Tuple[float, bool]:
        score = 50.0
        if pe is not None:
            pe = float(pe)
            if pe <= 0 or pe > 80:
                return 0.0, False
            score += 25 if 10 <= pe <= 30 else (10 if pe <= 50 else 0)
        if pb is not None:
            pb = float(pb)
            if pb < 0.5 or pb > 10:
                return 0.0, False
            if 1 <= pb <= 3:
                score += 15
        if debt_ratio is not None and float(debt_ratio) > 70:
            return 0.0, False
        if cf_ratio is not None:
            cf = float(cf_ratio)
            score += 15 if cf > 1 else (-15 if cf < 0.5 else 0)
        return min(100.0, round(score, 1)), True

    def analyze_track_a(self, code: str, price_df: pd.DataFrame, pe=None, pb=None, debt_ratio=None, cf_ratio=None) -> Optional[StockCandidate]:
        tech, ok_t = self._tech_gate_a(price_df)
        if not ok_t:
            return None
        fund, ok_f = self._fundamental_gate(pe, pb, debt_ratio, cf_ratio)
        if not ok_f:
            return None
        cycle, narrative = 70.0, 60.0
        comp = tech * 0.30 + fund * 0.35 + cycle * 0.20 + narrative * 0.15
        if comp < 55:
            return None
        close = float(price_df["close"].iloc[-1])
        ma20 = float(price_df["close"].tail(20).mean())
        return StockCandidate(code, code, "A", round(comp, 1), tech, fund, cycle, narrative, close, round(ma20 * 0.98, 2), round(close * 1.25, 2))

    def analyze_track_b(self, code: str, price_df: pd.DataFrame, sector_gain_today: float, sector_started_days: int) -> Optional[StockCandidate]:
        if not (1.5 <= sector_gain_today <= 4.0) or sector_started_days > 3:
            return None
        close = float(price_df["close"].iloc[-1])
        today_gain = float(price_df["close"].iloc[-1] / price_df["close"].iloc[-2] - 1) * 100
        high20 = float(price_df["close"].tail(20).max())
        volr = float(price_df["volume"].iloc[-1] / (price_df["volume"].tail(10).mean() + 1e-9))
        if today_gain > 1.5 or close / high20 > 0.95 or not (0.6 <= volr <= 0.85):
            return None
        comp = round((80 if 0.65 <= volr <= 0.8 else 60) * 0.5 + min(100, (1 - close / high20) * 500) * 0.5, 1)
        return StockCandidate(code, code, "B", comp, 60, 50, 60, 50, close, round(close * 0.95, 2), round(close * 1.15, 2))


class RiskAuditor:
    HARD_KEYWORDS = ["立案调查", "退市", "债务违约", "业绩大幅下滑", "财务造假", "实控人减持", "实控人质押", "实控人失联", "实控人被立案", "行政处罚"]
    MAX_SINGLE_POSITION = 0.20

    def audit(self, candidate: StockCandidate, alpha: float, news_text: str = "", fund_flow_5d: Optional[List[float]] = None, gain_20d: float = 0.0, turnover_today: float = 0.0, margin_trend: int = 0) -> FinalDecision:
        hard, soft = [], []
        for kw in self.HARD_KEYWORDS:
            if kw in (news_text or ""):
                hard.append(f"H3:{kw}")
                break
        if fund_flow_5d and len(fund_flow_5d) >= 5:
            neg = sum(1 for v in fund_flow_5d if v < 0)
            accel = fund_flow_5d[-1] < fund_flow_5d[-2] < 0
            if neg >= 4 and accel:
                hard.append("H4")
        if hard:
            return FinalDecision(candidate.code, candidate.name, candidate.track, "sell", alpha, 0.0, 1.0, 0.0, candidate.stop_loss_price, candidate.take_profit_price, hard, [], False)

        beta = 1.0
        if gain_20d > 0.25:
            soft.append("S1")
        if turnover_today > 12:
            soft.append("S2")
        if margin_trend <= -3:
            soft.append("S3")
        if soft:
            beta = 0.5

        pos = min(self.MAX_SINGLE_POSITION, alpha * beta * 1.0 * self.MAX_SINGLE_POSITION)
        score = candidate.composite_score
        action = "strong_buy" if score >= 80 else ("buy" if score >= 65 else ("hold" if score >= 45 else "reduce"))
        return FinalDecision(candidate.code, candidate.name, candidate.track, action, alpha, beta, 1.0, round(pos, 4), candidate.stop_loss_price, candidate.take_profit_price, [], soft, True)


class UltimateStrategy:
    def __init__(self):
        self.macro_filter = MacroFilter()
        self.industry_gate = IndustryGate()
        self.stock_selector = StockSelector()
        self.risk_auditor = RiskAuditor()

    def run(self, money_type: str, candidates: List[Dict], sector_name: str = "unknown", sector_price_series: Optional[pd.Series] = None, sector_etf_series: Optional[pd.Series] = None, sector_gain_today: float = 0.0, sector_started_days: int = 0) -> Dict:
        macro = self.macro_filter.analyze()
        if money_type == MoneyType.ETF:
            return {"macro": macro, "industry": None, "decisions": [], "summary": f"ETF mode alpha={macro.alpha}"}

        industry = self.industry_gate.check(sector_name, sector_price_series if sector_price_series is not None else pd.Series(dtype=float), sector_etf_series)
        if money_type == MoneyType.VALUE and not industry.passed:
            return {"macro": macro, "industry": industry, "decisions": [], "summary": "industry filtered"}

        selected: List[StockCandidate] = []
        for c in candidates:
            pdf = c.get("price_df")
            if pdf is None or len(pdf) < 20:
                continue
            if money_type == MoneyType.VALUE:
                s = self.stock_selector.analyze_track_a(c.get("code", ""), pdf, c.get("pe"), c.get("pb"), c.get("debt_ratio"), c.get("cf_ratio"))
            else:
                s = self.stock_selector.analyze_track_b(c.get("code", ""), pdf, sector_gain_today, sector_started_days)
            if s:
                s.name = c.get("name", s.code)
                selected.append(s)

        decisions: List[FinalDecision] = []
        for s in selected:
            src = next((x for x in candidates if x.get("code") == s.code), {})
            d = self.risk_auditor.audit(s, macro.alpha, src.get("news_text", ""), src.get("fund_flow_5d"), src.get("gain_20d", 0.0), src.get("turnover_today", 0.0), src.get("margin_trend", 0))
            decisions.append(d)

        return {"macro": macro, "industry": industry, "decisions": decisions, "summary": f"alpha={macro.alpha}, picks={len([x for x in decisions if x.passed])}"}


def run_daily(money_type: str = "value", candidates: Optional[List[Dict]] = None, sector_name: str = "unknown", sector_price_series: Optional[pd.Series] = None, **kwargs) -> Dict:
    return UltimateStrategy().run(money_type=money_type, candidates=candidates or [], sector_name=sector_name, sector_price_series=sector_price_series, **kwargs)


