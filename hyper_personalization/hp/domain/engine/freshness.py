from __future__ import annotations

import pandas as pd

REFERENCE_DAYS = 28
MIN_REFERENCE_DAYS = 7


def data_through(lines: pd.DataFrame, as_of, min_day_ratio: float) -> pd.Timestamp | None:
    as_of = pd.Timestamp(as_of).normalize()
    dates = lines.loc[lines["date"] < as_of, "date"]
    if dates.empty:
        return None
    counts = dates.value_counts().sort_index()
    counts = counts.reindex(pd.date_range(counts.index.min(), as_of - pd.Timedelta(days=1)), fill_value=0)
    ref = counts.rolling(REFERENCE_DAYS, min_periods=MIN_REFERENCE_DAYS).median().shift(1)
    complete = (counts > 0) & (ref.isna() | (counts >= min_day_ratio * ref))
    days = complete[complete].index
    return days.max() if len(days) else None


def assess(lines: pd.DataFrame, as_of, rules: dict) -> dict:
    as_of = pd.Timestamp(as_of).normalize()
    max_lag = int(rules.get("max_lag_days", 2))
    through = data_through(lines, as_of, float(rules.get("min_day_volume_ratio", 0.5)))
    lag = None if through is None else int((as_of - pd.Timedelta(days=1) - through).days)
    return {"as_of": str(as_of.date()), "through": None if through is None else str(through.date()),
            "lag_days": lag, "max_lag_days": max_lag, "stale": lag is None or lag > max_lag}


def covers(fresh: dict, day) -> bool:
    return fresh["through"] is not None and pd.Timestamp(fresh["through"]) >= pd.Timestamp(day)
