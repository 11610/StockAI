"""
政策预期差事件抽取与回测辅助模块。

首版目标：
1. 从 AkShare 提取中国和美国的利率类政策事件
2. 识别加息/降息/LPR 调整/降准等离散变更
3. 对齐上证指数交易日，生成事件研究表和日度政策信号
4. 自动抓取国常会、政治局会议等高层政策语义事件，手工事件 CSV 仅作为补充兜底

数据源原则：
- 默认优先使用 gov.cn 官方要闻语义抓取结果。
- 第三方财经媒体或博主解读只适合做线索，不直接作为结构化事件主数据源。
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional
import json
import logging
import warnings
from urllib.request import urlopen

import pandas as pd

try:
    import akshare as ak
except ImportError:  # pragma: no cover - 运行环境缺包时由调用方处理
    ak = None


logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parents[1]
MANUAL_POLICY_EVENT_PATH = ROOT_DIR / "data" / "policy_events_manual.csv"
GOV_NEWS_JSON_URL = "https://www.gov.cn/yaowen/liebiao/YAOWENLIEBIAO.json"

DATE_COLUMN_CANDIDATES = (
    "日期",
    "date",
    "时间",
    "月份",
    "生效日期",
    "调整日期",
    "公布时间",
    "trade_date",
)

IGNORED_NUMERIC_PATTERNS = (
    "上证",
    "深证",
    "沪深",
    "涨跌",
    "涨幅",
    "预测",
    "前值",
    "今值",
    "昨值",
    "备注",
)

POLICY_SOURCES = (
    {
        "source_name": "中国政策利率",
        "event_prefix": "china_policy_rate",
        "loader_name": "macro_bank_china_interest_rate",
        "easing_when_delta_negative": True,
    },
    {
        "source_name": "中国LPR",
        "event_prefix": "china_lpr",
        "loader_name": "macro_china_lpr",
        "easing_when_delta_negative": True,
    },
    {
        "source_name": "中国存款准备金率",
        "event_prefix": "china_rrr",
        "loader_name": "macro_china_reserve_requirement_ratio",
        "easing_when_delta_negative": True,
    },
    {
        "source_name": "美联储政策利率",
        "event_prefix": "us_policy_rate",
        "loader_name": "macro_bank_usa_interest_rate",
        "easing_when_delta_negative": True,
    },
)

EVENT_COLUMNS = [
    "event_date",
    "source_name",
    "event_type",
    "metric_name",
    "previous_value",
    "current_value",
    "forecast_value",
    "delta",
    "surprise_value",
    "direction",
    "signal_score",
    "signal_strength",
    "description",
]

OFFICIAL_SEMANTIC_RULES = (
    {
        "source_name": "中国政府网要闻",
        "event_type": "state_council_meeting",
        "metric_name": "国务院常务会议",
        "keywords": (
            "召开国务院常务会议",
            "李强主持召开国务院常务会议",
        ),
        "direction": "supportive",
        "signal_score": 1.2,
    },
    {
        "source_name": "中国政府网要闻",
        "event_type": "politburo_meeting",
        "metric_name": "政治局会议",
        "keywords": (
            "中共中央政治局召开会议",
            "中央政治局召开会议",
        ),
        "direction": "supportive",
        "signal_score": 1.8,
    },
)


def _to_datetime_series(series: pd.Series) -> pd.Series:
    text = series.astype(str).str.strip()
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    iso_mask = text.str.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", na=False)
    if iso_mask.any():
        parsed.loc[iso_mask] = pd.to_datetime(text.loc[iso_mask], errors="coerce")

    slash_mask = text.str.fullmatch(r"\d{4}/\d{1,2}/\d{1,2}", na=False)
    if slash_mask.any():
        parsed.loc[slash_mask] = pd.to_datetime(text.loc[slash_mask], errors="coerce")

    yyyymm_mask = parsed.isna() & text.str.fullmatch(r"\d{6}", na=False)
    if yyyymm_mask.any():
        parsed.loc[yyyymm_mask] = pd.to_datetime(
            text.loc[yyyymm_mask] + "01",
            format="%Y%m%d",
            errors="coerce",
        )

    yyyymmdd_mask = parsed.isna() & text.str.fullmatch(r"\d{8}", na=False)
    if yyyymmdd_mask.any():
        parsed.loc[yyyymmdd_mask] = pd.to_datetime(
            text.loc[yyyymmdd_mask],
            format="%Y%m%d",
            errors="coerce",
        )

    fallback_mask = parsed.isna()
    if fallback_mask.any():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            parsed.loc[fallback_mask] = pd.to_datetime(
                text.loc[fallback_mask],
                errors="coerce",
            )

    return parsed


def _to_numeric_series(series: pd.Series) -> pd.Series:
    cleaned = (
        series.astype(str)
        .str.replace(",", "", regex=False)
        .str.replace("%", "", regex=False)
        .str.replace("bp", "", regex=False)
        .str.replace("BP", "", regex=False)
        .str.strip()
    )
    cleaned = cleaned.replace({"": None, "nan": None, "None": None, "--": None})
    return pd.to_numeric(cleaned, errors="coerce")


def _pick_date_column(df: pd.DataFrame) -> str:
    for candidate in DATE_COLUMN_CANDIDATES:
        if candidate in df.columns:
            return candidate

    best_column = None
    best_score = -1
    for column in df.columns:
        score = _to_datetime_series(df[column]).notna().sum()
        if score > best_score:
            best_column = column
            best_score = score

    if not best_column or best_score < 2:
        raise ValueError(f"无法识别日期列: {list(df.columns)}")
    return best_column


def _pick_metric_columns(df: pd.DataFrame, date_column: str) -> list[str]:
    metrics: list[str] = []
    for column in df.columns:
        if column == date_column:
            continue
        if any(pattern in str(column) for pattern in IGNORED_NUMERIC_PATTERNS):
            continue

        numeric = _to_numeric_series(df[column])
        if numeric.notna().sum() >= 2:
            metrics.append(column)

    return metrics


def _resolve_direction_and_score(
    delta: float,
    source_meta: dict,
    forecast_value: Optional[float] = None,
    current_value: Optional[float] = None,
) -> tuple[str, float, float | pd._libs.missing.NAType]:
    easing_when_delta_negative = source_meta["easing_when_delta_negative"]
    surprise_value = pd.NA

    if pd.notna(forecast_value) and pd.notna(current_value):
        surprise_value = float(current_value) - float(forecast_value)
        if surprise_value != 0:
            supportive = surprise_value < 0 if easing_when_delta_negative else surprise_value > 0
            direction = "positive_surprise" if supportive else "negative_surprise"
            signal_score = 1.5 if supportive else -1.5
            return direction, signal_score, surprise_value

    supportive = delta < 0 if easing_when_delta_negative else delta > 0
    direction = "easing" if supportive else "tightening"
    signal_score = 1.0 if supportive else -1.0

    if pd.notna(forecast_value):
        signal_score *= 0.5

    return direction, signal_score, surprise_value


def _normalize_actual_previous_source(
    raw_df: pd.DataFrame,
    source_meta: dict,
    date_column: str,
) -> pd.DataFrame:
    if "今值" not in raw_df.columns or "前值" not in raw_df.columns:
        return pd.DataFrame()

    working = raw_df.copy()
    working["event_date"] = _to_datetime_series(working[date_column])
    working["current_value"] = _to_numeric_series(working["今值"])
    working["previous_value"] = _to_numeric_series(working["前值"])
    working["forecast_value"] = (
        _to_numeric_series(working["预测值"]) if "预测值" in working.columns else pd.NA
    )
    working["metric_name"] = (
        working["商品"].astype(str).str.strip().replace("", source_meta["source_name"])
        if "商品" in working.columns
        else source_meta["source_name"]
    )
    working = working.dropna(subset=["event_date", "current_value", "previous_value"])
    working["delta"] = working["current_value"] - working["previous_value"]
    working = working[working["delta"].ne(0)].copy()

    if working.empty:
        return pd.DataFrame(columns=EVENT_COLUMNS)

    directions = working.apply(
        lambda row: _resolve_direction_and_score(
            delta=row["delta"],
            source_meta=source_meta,
            forecast_value=row["forecast_value"],
            current_value=row["current_value"],
        ),
        axis=1,
    )
    working[["direction", "signal_score", "surprise_value"]] = pd.DataFrame(
        directions.tolist(),
        index=working.index,
    )
    working["signal_strength"] = working["delta"].abs()
    working["source_name"] = source_meta["source_name"]
    working["event_type"] = working["metric_name"].apply(
        lambda metric: source_meta["event_prefix"] + ":" + str(metric).replace(" ", "_")
    )
    working["description"] = working.apply(
        lambda row: (
            f"{source_meta['source_name']} {row['metric_name']} 从 {row['previous_value']:.4f} 调整到 "
            f"{row['current_value']:.4f}"
            + (
                f"，相对预测值偏差 {row['surprise_value']:.4f}"
                if pd.notna(row["surprise_value"])
                else ""
            )
        ),
        axis=1,
    )
    return working[EVENT_COLUMNS].sort_values(["event_date", "event_type"]).reset_index(drop=True)


def _normalize_policy_source(raw_df: pd.DataFrame, source_meta: dict) -> pd.DataFrame:
    if raw_df is None or raw_df.empty:
        return pd.DataFrame()

    date_column = _pick_date_column(raw_df)
    metric_columns = _pick_metric_columns(raw_df, date_column)
    if not metric_columns:
        event_df = _normalize_actual_previous_source(raw_df, source_meta, date_column)
        if not event_df.empty:
            return event_df
    if not metric_columns:
        raise ValueError(
            f"{source_meta['source_name']} 未找到可用的数值列: {list(raw_df.columns)}"
        )

    working = raw_df.copy()
    working["event_date"] = _to_datetime_series(working[date_column])
    working = working.dropna(subset=["event_date"]).sort_values("event_date")

    events: list[dict] = []
    for metric in metric_columns:
        metric_values = _to_numeric_series(working[metric])
        metric_frame = pd.DataFrame(
            {
                "event_date": working["event_date"],
                "current_value": metric_values,
            }
        ).dropna(subset=["current_value"])

        if metric_frame.empty:
            continue

        metric_frame = metric_frame.groupby("event_date", as_index=False).last()
        metric_frame["previous_value"] = metric_frame["current_value"].shift(1)
        metric_frame["delta"] = metric_frame["current_value"] - metric_frame["previous_value"]
        metric_frame = metric_frame[
            metric_frame["previous_value"].notna() & metric_frame["delta"].ne(0)
        ].copy()

        if metric_frame.empty:
            continue

        metric_frame["forecast_value"] = pd.NA
        metric_frame["surprise_value"] = pd.NA
        resolved = metric_frame.apply(
            lambda row: _resolve_direction_and_score(
                delta=row["delta"],
                source_meta=source_meta,
            ),
            axis=1,
        )
        metric_frame[["direction", "signal_score", "surprise_value"]] = pd.DataFrame(
            resolved.tolist(),
            index=metric_frame.index,
        )
        metric_frame["signal_strength"] = metric_frame["delta"].abs()
        metric_frame["source_name"] = source_meta["source_name"]
        metric_frame["event_type"] = (
            source_meta["event_prefix"] + ":" + str(metric).replace(" ", "_")
        )
        metric_frame["metric_name"] = metric
        metric_frame["description"] = metric_frame.apply(
            lambda row: (
                f"{source_meta['source_name']} {metric} 从 {row['previous_value']:.4f} "
                f"调整到 {row['current_value']:.4f}"
            ),
            axis=1,
        )
        events.append(metric_frame)

    if not events:
        return pd.DataFrame()

    normalized = pd.concat(events, ignore_index=True)
    return normalized[EVENT_COLUMNS].sort_values(["event_date", "event_type"]).reset_index(drop=True)


def _load_manual_policy_events(path: Path = MANUAL_POLICY_EVENT_PATH) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()

    manual_df = pd.read_csv(path)
    if manual_df.empty:
        return manual_df

    if "event_date" not in manual_df.columns:
        raise ValueError("手工政策事件文件缺少 event_date 列")

    manual_df = manual_df.copy()
    manual_df["event_date"] = _to_datetime_series(manual_df["event_date"])
    manual_df["source_name"] = manual_df.get("source_name", "手工政策事件")
    manual_df["event_type"] = manual_df.get("event_type", "manual_policy_event")
    manual_df["metric_name"] = manual_df.get("metric_name", "manual")
    manual_df["previous_value"] = manual_df.get("previous_value")
    manual_df["current_value"] = manual_df.get("current_value")
    manual_df["forecast_value"] = manual_df.get("forecast_value")
    manual_df["delta"] = pd.to_numeric(manual_df.get("delta", 0), errors="coerce")
    manual_df["surprise_value"] = pd.to_numeric(
        manual_df.get("surprise_value"), errors="coerce"
    )
    manual_df["signal_score"] = pd.to_numeric(
        manual_df.get("signal_score", 0), errors="coerce"
    ).fillna(0)
    manual_df["direction"] = manual_df.get("direction", "manual")
    manual_df["signal_strength"] = pd.to_numeric(
        manual_df.get("signal_strength", manual_df["signal_score"].abs()),
        errors="coerce",
    ).fillna(manual_df["signal_score"].abs())
    manual_df["description"] = manual_df.get("description", "手工维护的政策事件")

    return manual_df[EVENT_COLUMNS].dropna(subset=["event_date"])


def fetch_official_semantic_events(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> pd.DataFrame:
    """从中国政府网要闻 JSON 自动抽取国常会和政治局会议。"""
    try:
        with urlopen(GOV_NEWS_JSON_URL, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # pragma: no cover - 远端接口易波动
        logger.warning("拉取官方政策语义事件失败: %s", exc)
        return pd.DataFrame(columns=EVENT_COLUMNS)

    rows: list[dict] = []
    for item in payload:
        title = str(item.get("TITLE", "")).strip()
        link = str(item.get("URL", "")).strip()
        event_date = pd.to_datetime(item.get("DOCRELPUBTIME"), errors="coerce")
        if not title or pd.isna(event_date):
            continue

        for rule in OFFICIAL_SEMANTIC_RULES:
            if any(keyword in title for keyword in rule["keywords"]):
                rows.append(
                    {
                        "event_date": event_date,
                        "source_name": rule["source_name"],
                        "event_type": rule["event_type"],
                        "metric_name": rule["metric_name"],
                        "previous_value": pd.NA,
                        "current_value": pd.NA,
                        "forecast_value": pd.NA,
                        "delta": 1.0,
                        "surprise_value": pd.NA,
                        "direction": rule["direction"],
                        "signal_score": rule["signal_score"],
                        "signal_strength": abs(rule["signal_score"]),
                        "description": f"{title} | {link}",
                    }
                )
                break

    events = pd.DataFrame(rows, columns=EVENT_COLUMNS)
    if events.empty:
        return events

    if start_date:
        events = events[events["event_date"] >= pd.to_datetime(start_date)]
    if end_date:
        events = events[events["event_date"] <= pd.to_datetime(end_date)]

    events = events.sort_values(["event_date", "event_type", "description"]).reset_index(drop=True)
    return events.drop_duplicates(subset=["event_date", "event_type"], keep="first").reset_index(drop=True)


def fetch_policy_events(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    include_manual: bool = False,
    include_official_semantic: bool = True,
) -> pd.DataFrame:
    """获取政策事件表。"""
    frames: list[pd.DataFrame] = []

    if ak is None:
        logger.warning("akshare 未安装，仅尝试读取手工政策事件")
    else:
        for source_meta in POLICY_SOURCES:
            try:
                loader = getattr(ak, source_meta["loader_name"])
                normalized = _normalize_policy_source(loader(), source_meta)
                if not normalized.empty:
                    frames.append(normalized)
            except Exception as exc:  # pragma: no cover - 网络接口易波动
                logger.warning("拉取 %s 失败: %s", source_meta["source_name"], exc)

    if include_official_semantic:
        official_df = fetch_official_semantic_events(start_date=start_date, end_date=end_date)
        if not official_df.empty:
            frames.append(official_df)

    if include_manual:
        manual_df = _load_manual_policy_events()
        if not manual_df.empty:
            frames.append(manual_df)

    if not frames:
        return pd.DataFrame(
            columns=EVENT_COLUMNS
        )

    events = pd.concat(frames, ignore_index=True)
    events["event_date"] = pd.to_datetime(events["event_date"])
    events = events.sort_values(["event_date", "event_type"]).reset_index(drop=True)

    if start_date:
        events = events[events["event_date"] >= pd.to_datetime(start_date)]
    if end_date:
        events = events[events["event_date"] <= pd.to_datetime(end_date)]

    return events.reset_index(drop=True)


def load_shanghai_index(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> pd.DataFrame:
    """加载上证指数日线。"""
    if ak is None:
        raise ImportError("缺少 akshare，无法加载上证指数数据")

    index_df = ak.stock_zh_index_daily(symbol="sh000001").copy()
    index_df["date"] = pd.to_datetime(index_df["date"])
    index_df["close"] = pd.to_numeric(index_df["close"], errors="coerce")
    index_df = index_df.dropna(subset=["date", "close"]).sort_values("date")

    if start_date:
        index_df = index_df[index_df["date"] >= pd.to_datetime(start_date)]
    if end_date:
        index_df = index_df[index_df["date"] <= pd.to_datetime(end_date)]

    return index_df.reset_index(drop=True)


def align_events_to_trading_calendar(
    events_df: pd.DataFrame,
    index_df: pd.DataFrame,
) -> pd.DataFrame:
    """将事件日对齐到下一个交易日，避免周末和节假日错位。"""
    if events_df.empty:
        return events_df.copy()

    aligned = events_df.copy()
    trading_dates = index_df["date"].sort_values().reset_index(drop=True)
    positions = trading_dates.searchsorted(aligned["event_date"], side="left")

    effective_dates = []
    valid_mask = []
    for position in positions:
        if position >= len(trading_dates):
            effective_dates.append(pd.NaT)
            valid_mask.append(False)
        else:
            effective_dates.append(trading_dates.iloc[position])
            valid_mask.append(True)

    aligned["effective_date"] = effective_dates
    aligned = aligned[pd.Series(valid_mask, index=aligned.index)].copy()
    return aligned.reset_index(drop=True)


def attach_forward_returns(
    events_df: pd.DataFrame,
    index_df: pd.DataFrame,
    windows: Iterable[int] = (1, 5, 20),
) -> pd.DataFrame:
    """为每个事件附加未来 N 个交易日收益。"""
    if events_df.empty:
        return events_df.copy()

    aligned = align_events_to_trading_calendar(events_df, index_df)
    indexed_prices = index_df[["date", "close"]].reset_index(drop=True)
    indexed_prices["trade_index"] = indexed_prices.index
    lookup = indexed_prices.set_index("date")

    enriched_rows = []
    for _, event in aligned.iterrows():
        if event["effective_date"] not in lookup.index:
            continue

        entry_row = lookup.loc[event["effective_date"]]
        if isinstance(entry_row, pd.DataFrame):
            entry_row = entry_row.iloc[-1]

        trade_index = int(entry_row["trade_index"])
        entry_close = float(entry_row["close"])
        enriched = event.to_dict()
        enriched["entry_close"] = entry_close

        for window in windows:
            exit_index = trade_index + int(window)
            column = f"ret_{int(window)}d_fwd"
            if exit_index >= len(indexed_prices):
                enriched[column] = pd.NA
            else:
                exit_close = float(indexed_prices.iloc[exit_index]["close"])
                enriched[column] = exit_close / entry_close - 1

        enriched_rows.append(enriched)

    return pd.DataFrame(enriched_rows)


def summarize_event_study(events_with_returns: pd.DataFrame) -> pd.DataFrame:
    """汇总政策事件回测结果。"""
    if events_with_returns.empty:
        return pd.DataFrame()

    rows: list[dict] = []
    return_columns = [column for column in events_with_returns.columns if column.endswith("_fwd")]

    for (source_name, direction), group in events_with_returns.groupby(["source_name", "direction"]):
        row = {
            "source_name": source_name,
            "direction": direction,
            "event_count": len(group),
            "avg_signal_score": group["signal_score"].mean(),
            "avg_surprise_value": pd.to_numeric(
                group.get("surprise_value"), errors="coerce"
            ).dropna().mean(),
        }
        for column in return_columns:
            valid = pd.to_numeric(group[column], errors="coerce").dropna()
            row[f"{column}_mean"] = valid.mean() if not valid.empty else pd.NA
            row[f"{column}_win_rate"] = (valid > 0).mean() if not valid.empty else pd.NA
        rows.append(row)

    summary = pd.DataFrame(rows)
    return summary.sort_values(["source_name", "direction"]).reset_index(drop=True)


def build_daily_policy_signal(
    index_df: pd.DataFrame,
    events_df: pd.DataFrame,
    decay_days: int = 20,
) -> pd.DataFrame:
    """生成日度政策信号，可直接接入择时策略。"""
    daily = index_df[["date", "close"]].copy().reset_index(drop=True)
    daily["policy_signal"] = 0.0
    daily["policy_event_count"] = 0

    if events_df.empty:
        daily["policy_bias"] = "neutral"
        return daily

    aligned = align_events_to_trading_calendar(events_df, index_df)
    trade_index_lookup = daily.reset_index().set_index("date")["index"]

    for _, event in aligned.iterrows():
        if event["effective_date"] not in trade_index_lookup.index:
            continue

        start_idx = int(trade_index_lookup.loc[event["effective_date"]])
        daily.loc[start_idx, "policy_event_count"] += 1

        for offset in range(decay_days):
            target_idx = start_idx + offset
            if target_idx >= len(daily):
                break
            decay_weight = max(0.0, 1 - offset / decay_days)
            daily.loc[target_idx, "policy_signal"] += float(event["signal_score"]) * decay_weight

    daily["policy_bias"] = "neutral"
    daily.loc[daily["policy_signal"] > 0.5, "policy_bias"] = "supportive"
    daily.loc[daily["policy_signal"] < -0.5, "policy_bias"] = "restrictive"
    return daily


def save_manual_event_template(path: Path = MANUAL_POLICY_EVENT_PATH) -> Path:
    """创建手工政策事件模板，便于补充政治局会议等语义事件。"""
    if path.exists():
        return path

    template = pd.DataFrame(
        [
            {
                "event_date": "2025-09-24",
                "source_name": "手工政策事件",
                "event_type": "politburo_tone_change",
                "metric_name": "semantic_signal",
                "previous_value": "偏稳增长",
                "current_value": "显著偏宽松",
                "delta": 1,
                "direction": "easing",
                "signal_score": 1.5,
                "signal_strength": 1.5,
                "description": "政治局会议表述由稳增长转向更强刺激，可视为政策预期差正向事件",
            }
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    template.to_csv(path, index=False, encoding="utf-8-sig")
    return path


# ─────────────────────────────────────────────────────────────────────────────
# 政策语义事件分类（国常会 / 政治局会议 / 两会 / 中央经济工作会议）
# ─────────────────────────────────────────────────────────────────────────────

SEMANTIC_EVENT_WEIGHTS: dict[str, float] = {
    "politburo_tone_change": 2.0,   # 政治局会议表述变化（顶层信号，权重最高）
    "politburo_meeting": 1.8,
    "cewc_tone_change": 1.8,        # 中央经济工作会议定调
    "plenum_tone_change": 1.5,      # 三中/五中等全会定调
    "state_council_meeting": 1.2,
    "state_council_fiscal": 1.2,    # 国常会财政表述
    "state_council_rrr": 1.2,       # 国常会提及降准
    "fiscal_policy": 1.2,           # 人大财政政策变化
    "npc_government_report": 1.0,   # 两会政府工作报告
    "official_speech": 1.5,         # 关键官员超预期表述
    "china_lpr_cut": 1.5,
    "china_rrr_cut": 1.3,
    "china_policy_rate": 1.0,
    "liquidity_injection": 1.0,
}


def classify_policy_surprise(events_df: pd.DataFrame) -> pd.DataFrame:
    """
    对政策事件按「预期差」维度分级。

    分级规则（领先信号 vs 确认信号）：
    - 超预期正向（signal_score ≥ 1.5）：市场未完全定价，属于真正领先催化剂
    - 符合预期正向（0.5 ≤ score < 1.5）：已被部分定价，作为趋势确认
    - 中性（-0.5 < score < 0.5）：不构成明显方向信号
    - 符合预期负向（-1.5 < score ≤ -0.5）：偏收紧，警惕风险
    - 超预期负向（score ≤ -1.5）：政策意外收紧，降低仓位
    """
    if events_df.empty:
        return events_df.copy()

    import numpy as np

    df = events_df.copy()
    score = pd.to_numeric(df.get("signal_score", 0), errors="coerce").fillna(0)

    conditions = [
        score >= 1.5,
        (score >= 0.5) & (score < 1.5),
        (score > -0.5) & (score < 0.5),
        (score <= -0.5) & (score > -1.5),
        score <= -1.5,
    ]
    labels = ["超预期正向", "符合预期正向", "中性", "符合预期负向", "超预期负向"]
    df["surprise_tier"] = np.select(conditions, labels, default="中性")
    df["weighted_score"] = score * df["event_type"].apply(
        lambda t: SEMANTIC_EVENT_WEIGHTS.get(str(t).split(":")[0], 1.0)
    )
    return df


def get_politburo_meeting_events(events_df: pd.DataFrame) -> pd.DataFrame:
    """
    从完整事件表中筛出政治局/国常会/两会相关的语义事件。
    适合独立展示高层政策信号，不依赖量化利率变化。
    """
    semantic_types = set(SEMANTIC_EVENT_WEIGHTS.keys())
    mask = events_df["event_type"].apply(
        lambda t: any(t.startswith(s) for s in semantic_types)
    )
    return events_df[mask].copy().sort_values("event_date").reset_index(drop=True)
