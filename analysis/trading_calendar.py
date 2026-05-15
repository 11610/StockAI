"""A-share trading calendar helpers."""

from __future__ import annotations

from datetime import date, datetime
from functools import lru_cache
from typing import Iterable, Optional

import akshare as ak
import pandas as pd


def _coerce_date(value: date | datetime | pd.Timestamp | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, pd.Timestamp):
        return value.date()
    if isinstance(value, date):
        return value
    return pd.Timestamp(value).date()


@lru_cache(maxsize=1)
def load_a_share_trade_dates() -> tuple[date, ...]:
    calendar = ak.tool_trade_date_hist_sina().copy()
    trade_dates = pd.to_datetime(calendar["trade_date"]).dt.date
    return tuple(sorted(trade_dates.tolist()))


def is_a_share_trade_day(value: date | datetime | pd.Timestamp | str) -> bool:
    target = _coerce_date(value)
    return target in set(load_a_share_trade_dates())


def get_previous_trade_day(
    value: date | datetime | pd.Timestamp | str,
    include_current: bool = True,
) -> Optional[date]:
    target = _coerce_date(value)
    trade_dates = load_a_share_trade_dates()
    for trade_day in reversed(trade_dates):
        if include_current and trade_day <= target:
            return trade_day
        if not include_current and trade_day < target:
            return trade_day
    return None


def get_next_trade_day(
    value: date | datetime | pd.Timestamp | str,
    include_current: bool = True,
) -> Optional[date]:
    target = _coerce_date(value)
    trade_dates = load_a_share_trade_dates()
    for trade_day in trade_dates:
        if include_current and trade_day >= target:
            return trade_day
        if not include_current and trade_day > target:
            return trade_day
    return None


def filter_trade_days(values: Iterable[date | datetime | pd.Timestamp | str]) -> list[date]:
    trade_day_set = set(load_a_share_trade_dates())
    return [coerced for coerced in (_coerce_date(value) for value in values) if coerced in trade_day_set]