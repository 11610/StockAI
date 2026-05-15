"""Sector scout service for scanning strong industry boards."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

import akshare as ak
import numpy as np
import pandas as pd

from agent_runtime.analysis_logging import ProcessContext, record_error_event, log_reasoning_event
from agent_runtime.browser_scraper import fetch_sector_boards_playwright

# =============================================================================
# 板块扫描配置常量（集中管理，避免魔法值散布）
# =============================================================================

# 历史数据窗口
HIST_LOOKBACK_DAYS = 40          # 获取历史数据的天数
HIST_MIN_DAYS = 5                # 有效历史数据的最小天数

# 涨幅筛选阈值
SECTOR_PCT_MIN = 1.0             # 当日涨幅下限（%）
SECTOR_PCT_MAX = 5.0             # 当日涨幅上限（%）
SECTOR_PCT_BEARISH_MIN = 2.0     # 熊市模式下当日涨幅下限（%）

# 防接盘阈值
LAUNCH_DAYS_WARN = 6             # 启动天数≥此值直接排除
CUMULATIVE_10D_WARN = 15.0       # 10日累计涨幅>此值直接排除

# 成分股上涨比例阈值
UP_RATIO_MIN = 0.40              # 上涨家数比例下限

# 评分权重（五维评分）
SCORE_WEIGHTS = {
    "pct": 0.20,       # 当日涨幅
    "vol": 0.25,       # 量比
    "flow": 0.25,      # 资金流向
    "launch": 0.20,    # 启动阶段
    "up_ratio": 0.10,  # 成分股上涨比例
}

# 当日涨幅评分表：[(下限, 上限), 分数]
PCT_SCORE_TABLE = [
    ((1.5, 4.0), 90),
    ((4.0, float('inf')), 65),
    ((float('-inf'), 1.5), 45),
]

# 量比评分表
VOL_RATIO_SCORE_TABLE = [
    ((1.5, 3.0), 90),
    ((3.0, float('inf')), 60),
    ((1.2, 1.5), 45),
    ((float('-inf'), 1.2), 20),
]

# 资金流向评分
FLOW_SCORE_POSITIVE = 85
FLOW_SCORE_NEGATIVE = 20
FLOW_SCORE_MISSING = 50

# 启动阶段评分
LAUNCH_SCORE_EARLY = 100   # ≤2天
LAUNCH_SCORE_MID = 70      # 3-4天
LAUNCH_SCORE_LATE = 40     # 5天（接近警告线）



def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(str(value).replace("%", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return default



def _match_column(df: pd.DataFrame, keywords: List[str]) -> Optional[str]:
    for column in df.columns:
        text = str(column)
        if all(keyword in text for keyword in keywords):
            return column
    return None



def _sector_hist_features(sector_name: str) -> Dict[str, Any]:
    start_date = (date.today() - timedelta(days=HIST_LOOKBACK_DAYS)).strftime("%Y%m%d")
    end_date = date.today().strftime("%Y%m%d")
    try:
        hist = ak.stock_board_industry_hist_em(
            symbol=sector_name,
            period="daily",
            start_date=start_date,
            end_date=end_date,
            adjust="",
        )
    except Exception as exc:
        record_error_event(
            service="sector_scout",
            stage="_sector_hist_features",
            error=exc,
            error_key="sector_scout.board_hist_fetch_failed",
            context={"sector_name": sector_name},
            impact="板块历史行情获取失败，无法计算启动天数和累计涨幅。",
            workflow_fix="akshare失败时返回中性默认值，记录data_gap。",
        )
        hist = None
    if hist is None or hist.empty or len(hist) < HIST_MIN_DAYS:
        return {
            "launch_days": 0,
            "cumulative_10d": 0.0,
            "vol_ratio": 1.0,
        }

    pct_col = _match_column(hist, ["涨跌"]) or "涨跌幅"
    volume_col = _match_column(hist, ["成交", "额"]) or _match_column(hist, ["成交", "量"])

    pct_arr = pd.to_numeric(hist[pct_col], errors="coerce").fillna(0.0).values
    launch_days = 0
    for pct in reversed(pct_arr):
        if float(pct) > 0:
            launch_days += 1
        else:
            break

    cumulative_10d = float(np.sum(pct_arr[-10:])) if len(pct_arr) >= 10 else float(np.sum(pct_arr))

    vol_ratio = 1.0
    if volume_col:
        volume_arr = pd.to_numeric(hist[volume_col], errors="coerce").fillna(0.0).values
        if len(volume_arr) >= 6:
            base = float(np.mean(volume_arr[-6:-1]))
            today = float(volume_arr[-1])
            vol_ratio = today / (base + 1e-9)

    return {
        "launch_days": launch_days,
        "cumulative_10d": round(cumulative_10d, 2),
        "vol_ratio": round(vol_ratio, 2),
    }



def scan_strong_sectors(limit: int = 5, macro_bias: str = "neutral", context: Optional[ProcessContext] = None) -> List[Dict[str, Any]]:
    import time
    time.sleep(2)  # 频率控制：板块扫描前间隔2秒

    data_gaps: List[Dict[str, Any]] = []
    sector_df = None
    try:
        sector_df = ak.stock_board_industry_name_em()
    except Exception as exc:
        record_error_event(
            service="sector_scout",
            stage="scan_strong_sectors",
            error=exc,
            error_key="sector_scout.board_list_fetch_failed",
            context={},
            impact="板块列表获取失败，尝试浏览器降级。",
            workflow_fix="akshare失败时降级到Playwright抓取板块列表。",
        )
    if sector_df is None or sector_df.empty:
        try:
            sector_df = fetch_sector_boards_playwright()
        except Exception as exc2:
            record_error_event(
                service="sector_scout",
                stage="scan_strong_sectors_playwright",
                error=exc2,
                error_key="sector_scout.board_list_playwright_failed",
                context={},
                impact="浏览器降级也失败，板块扫描中断。",
                workflow_fix="Playwright失败时记录data_gap并返回空列表。",
            )
            data_gaps.append({"field": "sector_list", "reason": "板块列表获取失败（akshare+Playwright均失败）"})
    if sector_df is None or sector_df.empty:
        if context is not None:
            context.write_product(
                f"sector_{context.analysis_date}.json",
                __import__("json").dumps({
                    "analysis_date": context.analysis_date,
                    "agent": "sector_scout",
                    "stage": "sector",
                    "macro_input": {"rating": "中性", "position_coefficient": 0.5},
                    "sectors": [],
                    "excluded": [],
                    "data_gaps": data_gaps,
                }, ensure_ascii=False, default=str),
            )
        return []

    name_col = _match_column(sector_df, ["板块", "名称"]) or "板块名称"
    change_col = _match_column(sector_df, ["涨跌", "幅"]) or "涨跌幅"
    turnover_col = _match_column(sector_df, ["换手"]) or "换手率"
    up_col = _match_column(sector_df, ["上涨", "家"]) or "上涨家数"
    down_col = _match_column(sector_df, ["下跌", "家"]) or "下跌家数"

    flow_map: Dict[str, float] = {}
    try:
        # 检查接口是否存在（兼容不同 akshare 版本）
        if hasattr(ak, "stock_board_industry_fund_flow_rank"):
            flow_df = ak.stock_board_industry_fund_flow_rank(indicator="今日")
        elif hasattr(ak, "stock_sector_fund_flow_rank"):
            flow_df = ak.stock_sector_fund_flow_rank(indicator="今日")
        else:
            flow_df = None

        if flow_df is not None and not flow_df.empty:
            flow_name_col = _match_column(flow_df, ["名称"]) or _match_column(flow_df, ["板块"])
            flow_value_col = _match_column(flow_df, ["今日", "净流入"]) or _match_column(flow_df, ["主力", "净流入"])
            if flow_name_col and flow_value_col:
                for _, row in flow_df.iterrows():
                    flow_map[str(row[flow_name_col])] = _safe_float(row[flow_value_col], 0.0)
    except Exception as exc:
        record_error_event(
            service="sector_scout",
            stage="scan_strong_sectors",
            error=exc,
            error_key="sector_scout.fund_flow_fetch_failed",
            context={},
            impact="板块资金流向获取失败，资金流向评分将使用中性默认值。",
            workflow_fix="记录data_gap，使用中性评分继续扫描。",
        )
        flow_map = {}
        data_gaps.append({"field": "fund_flow", "reason": "板块资金流向获取失败"})

    top_sectors = sector_df.sort_values(change_col, ascending=False).head(25)
    results: List[Dict[str, Any]] = []

    for _, row in top_sectors.iterrows():
        sector_name = str(row[name_col])
        today_pct = _safe_float(row[change_col], 0.0)
        if today_pct < SECTOR_PCT_MIN or today_pct > SECTOR_PCT_MAX:
            continue
        if macro_bias == "bearish" and today_pct < SECTOR_PCT_BEARISH_MIN:
            continue

        hist_features = _sector_hist_features(sector_name)
        launch_days = hist_features["launch_days"]
        cumulative_10d = hist_features["cumulative_10d"]
        vol_ratio = hist_features["vol_ratio"]

        if launch_days >= LAUNCH_DAYS_WARN or cumulative_10d > CUMULATIVE_10D_WARN:
            continue

        up_count = int(_safe_float(row.get(up_col, 0), 0.0)) if up_col else 0
        down_count = int(_safe_float(row.get(down_col, 0), 0.0)) if down_col else 0
        up_ratio = up_count / (up_count + down_count + 1e-9) if (up_count + down_count) else 0.5
        if up_ratio < UP_RATIO_MIN:
            continue

        turnover = _safe_float(row.get(turnover_col, 0.0), 0.0) if turnover_col else 0.0
        net_flow = flow_map.get(sector_name)

        if 1.5 <= today_pct <= 4.0:
            score1 = 90
        elif today_pct >= 4.0:
            score1 = 65
        else:
            score1 = 45

        if 1.5 <= vol_ratio <= 3.0:
            score2 = 90
        elif vol_ratio > 3.0:
            score2 = 60
        elif vol_ratio >= 1.2:
            score2 = 45
        else:
            score2 = 20

        if net_flow is None:
            score3 = 50
        elif net_flow > 0:
            score3 = 85
        else:
            score3 = 20

        if launch_days <= 2:
            score4 = 100
        elif launch_days == 3:
            score4 = 70
        else:
            score4 = 35

        score5 = 50
        total = round(
            score1 * SCORE_WEIGHTS["pct"]
            + score2 * SCORE_WEIGHTS["vol"]
            + score3 * SCORE_WEIGHTS["flow"]
            + score4 * SCORE_WEIGHTS["launch"]
            + score5 * SCORE_WEIGHTS["up_ratio"],
            1,
        )
        if total < 60:
            continue

        recommendation = "明日关注"
        if total >= 75:
            recommendation = "优先跟踪"
        elif launch_days >= 4:
            recommendation = "谨慎观察"

        results.append(
            {
                "sector": sector_name,
                "today_pct": round(today_pct, 2),
                "launch_days": launch_days,
                "cumulative_10d": cumulative_10d,
                "turnover": round(turnover, 2),
                "vol_ratio": vol_ratio,
                "up_ratio": round(up_ratio, 2),
                "net_flow": None if net_flow is None else round(net_flow, 2),
                "score": total,
                "recommendation": recommendation,
            }
        )

    results.sort(key=lambda item: item["score"], reverse=True)
    if context is not None:
        context.register_stage(
            "sector",
            {"sector_count": len(results), "top_sector": results[0]["sector"] if results else None, "macro_bias": macro_bias},
        )
        # 写入统一格式的产物文件
        import json as _json
        context.write_product(
            f"sector_{context.analysis_date}.json",
            _json.dumps({
                "analysis_date": context.analysis_date,
                "agent": "sector_scout",
                "stage": "sector",
                "macro_input": {
                    "rating": "偏多" if macro_bias == "bullish" else "偏空" if macro_bias == "bearish" else "中性",
                    "position_coefficient": 0.8 if macro_bias == "bullish" else 0.3 if macro_bias == "bearish" else 0.5,
                },
                "sectors": results[:limit],
                "excluded": [],
                "data_gaps": data_gaps,
            }, ensure_ascii=False, default=str),
        )
    return results[:limit]


if __name__ == "__main__":
    import json

    print(json.dumps(scan_strong_sectors(), ensure_ascii=False, indent=2))
