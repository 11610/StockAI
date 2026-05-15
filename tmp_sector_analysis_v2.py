import sys
sys.stdout.reconfigure(encoding="utf-8")
import json
import time
from datetime import date, timedelta
from typing import Any, Dict, List, Optional
import pandas as pd
from playwright.sync_api import sync_playwright

# =============================================================================
# Configuration
# =============================================================================
ANALYSIS_DATE = "2026-05-11"
SECTOR_PCT_MIN = 1.0
SECTOR_PCT_MAX = 5.0
UP_RATIO_MIN = 0.40
SCORE_WEIGHTS = {
    "pct": 0.20,
    "vol": 0.25,
    "flow": 0.25,
    "launch": 0.20,
    "up_ratio": 0.10,
}

# =============================================================================
# Data Fetching via Playwright
# =============================================================================

def fetch_sector_list() -> pd.DataFrame:
    """Fetch sector list with complete fields from Eastmoney delay API."""
    url = (
        "http://push2delay.eastmoney.com/api/qt/clist/get"
        "?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f3"
        "&fs=m:90+t:2+f:!50"
        "&fields=f12,f14,f3,f4,f5,f6,f7,f8,f9,f10,f104,f105,f106,f128,f136,f140,f141"
    )
    try:
        with sync_playwright() as p:
            request = p.request.new_context()
            response = request.get(url, timeout=30000)
            if response.status != 200:
                return pd.DataFrame()
            data = response.json()
            diff = data.get("data", {}).get("diff", [])
            if not diff:
                return pd.DataFrame()
            df = pd.DataFrame(diff)
            rename_map = {
                "f12": "板块代码",
                "f14": "板块名称",
                "f3": "涨跌幅",
                "f4": "涨跌额",
                "f5": "成交量",
                "f6": "成交额",
                "f7": "振幅",
                "f8": "换手率",
                "f9": "市盈率",
                "f10": "市净率",
                "f104": "上涨家数",
                "f105": "下跌家数",
                "f106": "平盘家数",
                "f128": "领涨股",
                "f136": "领涨股涨跌幅",
                "f140": "领涨股代码",
                "f141": "领涨股市场",
            }
            df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
            numeric_cols = ["涨跌幅", "成交额", "换手率", "上涨家数", "下跌家数", "平盘家数", "领涨股涨跌幅"]
            for col in numeric_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")
            return df
    except Exception as e:
        print(f"Sector list fetch error: {e}")
        return pd.DataFrame()


def fetch_fund_flow() -> Dict[str, float]:
    """Fetch sector fund flow from Eastmoney delay API."""
    url = (
        "http://push2delay.eastmoney.com/api/qt/clist/get"
        "?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f62"
        "&fs=m:90+t:2+f:!50"
        "&fields=f12,f14,f62,f66,f69,f72,f75,f78,f81,f84,f87"
    )
    flow_map = {}
    try:
        with sync_playwright() as p:
            request = p.request.new_context()
            response = request.get(url, timeout=30000)
            if response.status != 200:
                return flow_map
            data = response.json()
            diff = data.get("data", {}).get("diff", [])
            for item in diff:
                name = item.get("f14")
                net = item.get("f62")
                if name and net is not None:
                    try:
                        flow_map[name] = float(net) / 1e8  # Convert to 亿
                    except (TypeError, ValueError):
                        pass
            return flow_map
    except Exception as e:
        print(f"Fund flow fetch error: {e}")
        return flow_map


# =============================================================================
# Scoring
# =============================================================================

def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or pd.isna(value):
            return default
        return float(str(value).replace("%", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def compute_score(
    today_pct: float,
    vol_ratio: float,
    net_flow: Optional[float],
    launch_days: int,
    up_ratio: float,
) -> Dict[str, Any]:
    # Score 1: 今日涨幅
    if 1.5 <= today_pct <= 4.0:
        score1 = 90
    elif today_pct >= 4.0:
        score1 = 65
    else:
        score1 = 45

    # Score 2: 量比
    if 1.5 <= vol_ratio <= 3.0:
        score2 = 90
    elif vol_ratio > 3.0:
        score2 = 60
    elif vol_ratio >= 1.2:
        score2 = 45
    else:
        score2 = 20

    # Score 3: 资金流向 (differentiated by magnitude)
    if net_flow is None:
        score3 = 50
    elif net_flow > 20:
        score3 = 100
    elif net_flow > 10:
        score3 = 95
    elif net_flow > 5:
        score3 = 90
    elif net_flow > 0:
        score3 = 80
    else:
        score3 = 20

    # Score 4: 启动阶段
    if launch_days <= 2:
        score4 = 100
    elif launch_days == 3:
        score4 = 70
    else:
        score4 = 35

    # Score 5: 上涨家数比例
    if up_ratio >= 0.95:
        score5 = 100
    elif up_ratio >= 0.85:
        score5 = 90
    elif up_ratio >= 0.70:
        score5 = 75
    elif up_ratio >= 0.60:
        score5 = 60
    elif up_ratio >= 0.40:
        score5 = 50
    else:
        score5 = 30

    total = round(
        score1 * SCORE_WEIGHTS["pct"]
        + score2 * SCORE_WEIGHTS["vol"]
        + score3 * SCORE_WEIGHTS["flow"]
        + score4 * SCORE_WEIGHTS["launch"]
        + score5 * SCORE_WEIGHTS["up_ratio"],
        1,
    )

    return {
        "score_pct": score1,
        "score_vol": score2,
        "score_flow": score3,
        "score_launch": score4,
        "score_up_ratio": score5,
        "total_score": total,
    }


# =============================================================================
# Main Analysis
# =============================================================================

def main():
    data_gaps = []
    
    # Fetch sector list
    print("Fetching sector list...")
    sector_df = fetch_sector_list()
    if sector_df.empty:
        print("Failed to fetch sector list!")
        data_gaps.append({"field": "sector_list", "reason": "板块列表获取失败（Playwright）"})
        return
    print(f"Got {len(sector_df)} sectors")
    print(f"Top 5 by pct: {sector_df.nlargest(5, '涨跌幅')[['板块名称', '涨跌幅']].to_dict('records')}")

    # Fetch fund flow
    print("Fetching fund flow...")
    flow_map = fetch_fund_flow()
    if not flow_map:
        data_gaps.append({"field": "fund_flow", "reason": "板块资金流向获取失败"})
    print(f"Got fund flow for {len(flow_map)} sectors")

    # Process and score
    candidates = []
    excluded = []

    for _, row in sector_df.iterrows():
        sector_name = row.get("板块名称", "")
        if sector_name is None or (isinstance(sector_name, float) and pd.isna(sector_name)):
            sector_name = ""
        else:
            sector_name = str(sector_name)
        
        today_pct = safe_float(row.get("涨跌幅"), 0.0)
        turnover = safe_float(row.get("换手率"), 0.0)
        turnover_amount = safe_float(row.get("成交额"), 0.0) / 1e8  # Convert to 亿
        up_count = safe_float(row.get("上涨家数"), 0.0)
        down_count = safe_float(row.get("下跌家数"), 0.0)
        flat_count = safe_float(row.get("平盘家数"), 0.0)
        total_stocks = up_count + down_count + flat_count
        up_ratio = up_count / total_stocks if total_stocks > 0 else 0.5

        # Filter: pct range
        if today_pct < SECTOR_PCT_MIN or today_pct > SECTOR_PCT_MAX:
            if today_pct > SECTOR_PCT_MAX:
                excluded.append({
                    "sector": sector_name,
                    "today_pct": round(today_pct, 2),
                    "reason": "当日涨幅超过5%，过热排除",
                })
            continue

        # Filter: up ratio
        if up_ratio < UP_RATIO_MIN:
            excluded.append({
                "sector": sector_name,
                "today_pct": round(today_pct, 2),
                "reason": f"上涨家数占比{up_ratio:.0%}低于40%",
            })
            continue

        net_flow = flow_map.get(sector_name)

        # Missing history data: use neutral defaults
        launch_days = 3  # Mid-stage (score 70)
        cumulative_10d = 7.5  # Moderate, not triggering exclusion
        vol_ratio = 1.5  # Neutral healthy volume

        scores = compute_score(today_pct, vol_ratio, net_flow, launch_days, up_ratio)
        total = scores["total_score"]

        if total < 60:
            excluded.append({
                "sector": sector_name,
                "today_pct": round(today_pct, 2),
                "reason": f"综合评分{total}低于60",
            })
            continue

        # Determine recommendation
        if total >= 75:
            recommendation = "优先跟踪"
        elif launch_days >= 4:
            recommendation = "谨慎观察"
        else:
            recommendation = "明日关注"

        candidates.append({
            "sector": sector_name,
            "code": str(row.get("板块代码", "")),
            "today_pct": round(today_pct, 2),
            "launch_days": launch_days,
            "cumulative_10d": cumulative_10d,
            "turnover": round(turnover, 2),
            "turnover_amount_yl": round(turnover_amount, 2),
            "vol_ratio": vol_ratio,
            "up_ratio": round(up_ratio, 2),
            "up_count": int(up_count),
            "down_count": int(down_count),
            "net_flow_yl": None if net_flow is None else round(net_flow, 2),
            "score": total,
            "score_breakdown": scores,
            "recommendation": recommendation,
            "leading_stock": str(row.get("领涨股", "")),
            "leading_stock_change": safe_float(row.get("领涨股涨跌幅"), 0.0),
        })

    # Sort by score descending
    candidates.sort(key=lambda x: x["score"], reverse=True)

    print(f"\nAll candidates ({len(candidates)}):")
    for c in candidates[:15]:
        print(f"  {c['sector']}: 涨幅{c['today_pct']}% 评分{c['score']} 资金{c['net_flow_yl']}亿 up_ratio={c['up_ratio']}")

    # Record history data gap
    data_gaps.append({
        "field": "sector_history",
        "reason": "板块历史行情接口（akshare+Playwright）均无法获取，启动天数、10日累计涨幅、量比使用中性默认值",
        "impact": "启动阶段评分和量能评分基于中性假设，实际风险可能不同",
    })

    if not flow_map:
        data_gaps.append({
            "field": "fund_flow",
            "reason": "板块资金流向接口（akshare+Playwright）无法获取完整数据",
            "impact": "资金流向评分使用中性默认值50分",
        })

    # Build output
    output = {
        "analysis_date": ANALYSIS_DATE,
        "agent": "sector_scout",
        "stage": "sector",
        "macro_input": {
            "rating": "中性偏多",
            "position_coefficient": 0.65,
            "emotion_stage": "火热",
        },
        "market_summary": {
            "total_sectors": len(sector_df),
            "rising_sectors": int((sector_df["涨跌幅"] > 0).sum()),
            "falling_sectors": int((sector_df["涨跌幅"] < 0).sum()),
        },
        "sectors": candidates[:5],
        "excluded": excluded[:20],
        "data_gaps": data_gaps,
        "notes": [
            "板块历史数据（K线、启动天数、量比）因数据源故障使用中性默认值，实际决策建议结合盘面观察",
            "量能评分基于换手率中性假设，建议结合分时图确认",
            "题材催化剂需人工确认，建议搜索板块名称+近期政策/事件",
        ],
    }

    # Write output
    output_path = f"D:\\StockAI\\data\\products\\sector_{ANALYSIS_DATE}.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n分析完成！推荐板块数: {len(candidates[:5])}")
    print(f"排除板块数: {len(excluded)}")
    print(f"产物已写入: {output_path}")


if __name__ == "__main__":
    main()
