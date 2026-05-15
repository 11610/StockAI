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
                        flow_map[name] = float(net) / 1e8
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


def score_pct(today_pct: float) -> int:
    """More granular pct scoring within the safe zone."""
    if today_pct > 5.0:
        return 0  # Excluded anyway
    elif today_pct >= 4.0:
        return 65
    elif today_pct >= 3.5:
        return 98
    elif today_pct >= 3.0:
        return 95
    elif today_pct >= 2.5:
        return 92
    elif today_pct >= 2.0:
        return 88
    elif today_pct >= 1.5:
        return 85
    elif today_pct >= 1.0:
        return 45
    elif today_pct >= 0.5:
        return 30
    else:
        return 0


def score_vol(vol_ratio: float) -> int:
    if 1.5 <= vol_ratio <= 3.0:
        return 90
    elif vol_ratio > 3.0:
        return 60
    elif vol_ratio >= 1.2:
        return 45
    else:
        return 20


def score_flow(net_flow: Optional[float]) -> int:
    if net_flow is None:
        return 50
    elif net_flow > 50:
        return 100
    elif net_flow > 20:
        return 95
    elif net_flow > 10:
        return 90
    elif net_flow > 5:
        return 85
    elif net_flow > 0:
        return 75
    else:
        return 20


def score_launch(launch_days: int) -> int:
    if launch_days <= 2:
        return 100
    elif launch_days == 3:
        return 70
    else:
        return 35


def score_up_ratio(up_ratio: float) -> int:
    if up_ratio >= 0.95:
        return 100
    elif up_ratio >= 0.85:
        return 90
    elif up_ratio >= 0.70:
        return 75
    elif up_ratio >= 0.60:
        return 60
    elif up_ratio >= 0.40:
        return 50
    else:
        return 30


def compute_score(
    today_pct: float,
    vol_ratio: float,
    net_flow: Optional[float],
    launch_days: int,
    up_ratio: float,
) -> Dict[str, Any]:
    s1 = score_pct(today_pct)
    s2 = score_vol(vol_ratio)
    s3 = score_flow(net_flow)
    s4 = score_launch(launch_days)
    s5 = score_up_ratio(up_ratio)

    total = round(
        s1 * SCORE_WEIGHTS["pct"]
        + s2 * SCORE_WEIGHTS["vol"]
        + s3 * SCORE_WEIGHTS["flow"]
        + s4 * SCORE_WEIGHTS["launch"]
        + s5 * SCORE_WEIGHTS["up_ratio"],
        1,
    )

    return {
        "score_pct": s1,
        "score_vol": s2,
        "score_flow": s3,
        "score_launch": s4,
        "score_up_ratio": s5,
        "total_score": total,
    }


# =============================================================================
# Main Analysis
# =============================================================================

def main():
    data_gaps = []
    
    print("Fetching sector list...")
    sector_df = fetch_sector_list()
    if sector_df.empty:
        data_gaps.append({"field": "sector_list", "reason": "板块列表获取失败（Playwright）"})
        return
    print(f"Got {len(sector_df)} sectors")

    print("Fetching fund flow...")
    flow_map = fetch_fund_flow()
    if not flow_map:
        data_gaps.append({"field": "fund_flow", "reason": "板块资金流向获取失败"})
    print(f"Got fund flow for {len(flow_map)} sectors")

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
        turnover_amount = safe_float(row.get("成交额"), 0.0) / 1e8
        up_count = safe_float(row.get("上涨家数"), 0.0)
        down_count = safe_float(row.get("下跌家数"), 0.0)
        flat_count = safe_float(row.get("平盘家数"), 0.0)
        total_stocks = up_count + down_count + flat_count
        up_ratio = up_count / total_stocks if total_stocks > 0 else 0.5

        # Exclusion filters
        if today_pct > SECTOR_PCT_MAX:
            excluded.append({
                "sector": sector_name,
                "today_pct": round(today_pct, 2),
                "reason": f"当日涨幅{today_pct:.2f}%超过5%，过热排除（接盘风险）",
            })
            continue

        if today_pct < SECTOR_PCT_MIN:
            continue  # Just skip, not worth tracking in excluded

        if up_ratio < UP_RATIO_MIN:
            excluded.append({
                "sector": sector_name,
                "today_pct": round(today_pct, 2),
                "reason": f"上涨家数占比{up_ratio:.0%}低于40%，板块内部分化严重",
            })
            continue

        net_flow = flow_map.get(sector_name)

        # Missing history data: neutral defaults
        launch_days = 3
        cumulative_10d = 7.5
        vol_ratio = 1.5

        scores = compute_score(today_pct, vol_ratio, net_flow, launch_days, up_ratio)
        total = scores["total_score"]

        if total < 60:
            excluded.append({
                "sector": sector_name,
                "today_pct": round(today_pct, 2),
                "reason": f"综合评分{total}低于60",
            })
            continue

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

    # Deduplicate similar sectors (e.g., 证券Ⅱ and 证券Ⅲ)
    seen_base_names = set()
    deduped_candidates = []
    for c in candidates:
        base = c["sector"].replace("Ⅱ", "").replace("Ⅲ", "").strip()
        if base not in seen_base_names:
            seen_base_names.add(base)
            deduped_candidates.append(c)

    # Select top 5
    top_candidates = deduped_candidates[:5]

    # Add catalyst notes
    catalyst_map = {
        "磁性材料": "稀土永磁/新能源电机需求，待人工确认近期政策",
        "激光设备": "高端制造/工业自动化/光伏设备升级，待人工确认订单数据",
        "电子": "消费电子复苏/AI终端/半导体周期回暖，待人工确认业绩预期",
        "通信网络设备及器件": "5G-A/6G基建/算力网络，待人工确认招标进展",
        "分立器件": "功率半导体/新能源汽车/光伏逆变器，待人工确认产能利用率",
        "元件": "被动元件涨价/库存周期见底，待人工确认MLCC订单",
        "印制电路板": "AI服务器/高速通信PCB，待人工确认英伟达链订单",
        "电信运营商": "高股息/数字基建/算力网络，待人工确认分红政策",
        "生物制品": "创新药/疫苗/生物类似药，待人工确认管线进展",
        "火力发电": "电力改革/容量电价/高股息，待人工确认煤价走势",
    }

    for c in top_candidates:
        c["catalyst"] = catalyst_map.get(c["sector"], "待人工确认，建议搜索板块名+近期政策/事件")
        # Compute a more descriptive "reason"
        reasons = []
        if c["today_pct"] >= 3.0:
            reasons.append(f"涨幅{c['today_pct']}%处于强势区间")
        elif c["today_pct"] >= 1.5:
            reasons.append(f"涨幅{c['today_pct']}%温和放量")
        else:
            reasons.append(f"涨幅{c['today_pct']}%偏保守")
        
        if c["up_ratio"] >= 0.9:
            reasons.append(f"板块内{c['up_ratio']*100:.0f}%个股上涨，普涨格局")
        elif c["up_ratio"] >= 0.7:
            reasons.append(f"板块内{c['up_ratio']*100:.0f}%个股上涨，多数走强")
        
        if c["net_flow_yl"] is not None:
            if c["net_flow_yl"] > 20:
                reasons.append(f"主力净流入{c['net_flow_yl']:.1f}亿，资金大幅抢筹")
            elif c["net_flow_yl"] > 5:
                reasons.append(f"主力净流入{c['net_flow_yl']:.1f}亿，资金流入积极")
            elif c["net_flow_yl"] > 0:
                reasons.append(f"主力净流入{c['net_flow_yl']:.1f}亿，资金小幅流入")
            else:
                reasons.append(f"主力资金流出{c['net_flow_yl']:.1f}亿")
        
        reasons.append("启动阶段为中性假设（第3天），建议结合K线确认")
        c["selection_reason"] = "；".join(reasons)

    # Record data gaps
    data_gaps.append({
        "field": "sector_history",
        "reason": "板块历史行情接口（akshare+Playwright）均无法获取，启动天数、10日累计涨幅、量比使用中性默认值",
        "impact": "启动阶段评分和量能评分基于中性假设（第3天启动、量比1.5），实际风险可能不同",
    })
    if not flow_map:
        data_gaps.append({
            "field": "fund_flow",
            "reason": "板块资金流向接口（akshare+Playwright）无法获取完整数据",
            "impact": "资金流向评分使用中性默认值50分",
        })

    # Build rich output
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
            "total_sectors_scanned": len(sector_df),
            "rising_sectors": int((sector_df["涨跌幅"] > 0).sum()),
            "falling_sectors": int((sector_df["涨跌幅"] < 0).sum()),
            "avg_change_pct": round(float(sector_df["涨跌幅"].mean()), 2),
        },
        "sectors": top_candidates,
        "excluded": excluded[:20],
        "data_gaps": data_gaps,
        "notes": [
            "【重要】板块历史数据（K线、启动天数、量比）因数据源故障使用中性默认值，实际决策建议结合盘面观察",
            "量能评分基于换手率中性假设，建议结合分时图确认放量真实性",
            "题材催化剂标注为'待人工确认'，入场前必须搜索板块名+近期政策/事件/订单验证",
            "当前宏观评级中性偏多、情绪火热，建议仓位系数0.6~0.7，避免追高",
        ],
    }

    output_path = f"D:\\StockAI\\data\\products\\sector_{ANALYSIS_DATE}.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n分析完成！")
    print(f"推荐板块数: {len(top_candidates)}")
    print(f"排除板块数: {len(excluded)}")
    print(f"产物已写入: {output_path}")
    print("\n推荐板块:")
    for c in top_candidates:
        print(f"  {c['sector']}: 涨幅{c['today_pct']}% 评分{c['score']} 资金{c['net_flow_yl']}亿")


if __name__ == "__main__":
    main()
