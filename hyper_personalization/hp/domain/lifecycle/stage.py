from __future__ import annotations

import numpy as np
import pandas as pd

NEW, GROWING, MATURE, DECLINING, LAPSED = "baru", "tumbuh", "matang", "menurun", "hilang"
ORDER = [NEW, GROWING, MATURE, DECLINING, LAPSED]
CODE = {s: i for i, s in enumerate(ORDER)}
COLS = ["lc_tenure_log", "lc_spend_trend", "lc_visit_trend", "lc_overdue", "lc_stage"]
NEUTRAL = {"lc_tenure_log": float(np.log1p(365)), "lc_spend_trend": 0.0, "lc_visit_trend": 0.0, "lc_overdue": 1.0,
           "lc_stage": float(CODE[MATURE])}
DEFAULTS = {"window_days": 90, "new_days": 90, "grow_ratio": 1.2, "decline_ratio": 0.7, "declining_overdue": 1.5,
            "lapsed_overdue": 3.0, "lapsed_min_days": 60, "shrink_k": 3.0}


def profile(lines: pd.DataFrame, as_of, r: dict | None = None) -> pd.DataFrame:
    r = {**DEFAULTS, **(r or {})}
    as_of = pd.Timestamp(as_of)
    w = int(r["window_days"])
    m = (lines["ts"] < as_of) & lines["account_id"].notna() & (lines["ts"] >= as_of - pd.Timedelta(days=730))
    h = lines.loc[m, ["account_id", "date", "net_sales"]]
    h = h.assign(account_id=h["account_id"].astype(str), date=pd.to_datetime(h["date"]))
    if h.empty:
        return pd.DataFrame(columns=COLS + ["stage"])
    days = h.groupby(["account_id", "date"])["net_sales"].sum().reset_index()
    g = days.groupby("account_id")
    first, last = g["date"].min(), g["date"].max()
    tenure = (as_of.normalize() - first).dt.days.astype(float)
    recency = (as_of.normalize() - last).dt.days.astype(float)
    gap = days.sort_values(["account_id", "date"]).groupby("account_id")["date"].diff().dt.days
    gi = gap.groupby(days["account_id"]).agg(["median", "count"])
    prior = float(gi.loc[gi["count"] >= 2, "median"].median()) if (gi["count"] >= 2).any() else 14.0
    k = float(r["shrink_k"])
    interval = ((gi["count"] * gi["median"].fillna(prior) + k * prior) / (gi["count"] + k)).reindex(tenure.index)
    cur = days[days["date"] >= as_of - pd.Timedelta(days=w)].groupby("account_id")
    prev = days[(days["date"] < as_of - pd.Timedelta(days=w)) & (days["date"] >= as_of - pd.Timedelta(days=2 * w))]
    prev = prev.groupby("account_id")
    s1 = cur["net_sales"].sum().reindex(tenure.index).fillna(0.0).clip(lower=0)
    s0 = prev["net_sales"].sum().reindex(tenure.index).fillna(0.0).clip(lower=0)
    v1 = cur.size().reindex(tenure.index).fillna(0).astype(float)
    v0 = prev.size().reindex(tenure.index).fillna(0).astype(float)
    out = pd.DataFrame({"lc_tenure_log": np.log1p(tenure), "lc_spend_trend": np.log1p(s1) - np.log1p(s0),
                        "lc_visit_trend": np.log1p(v1) - np.log1p(v0),
                        "lc_overdue": (recency / interval.clip(lower=1.0)).clip(upper=20.0)})
    out["stage"] = classify(tenure, recency, out["lc_overdue"], s1, s0, v1, r)
    out["lc_stage"] = out["stage"].map(CODE).astype(float)
    out.index.name = "account_id"
    return out[COLS + ["stage"]]


def classify(tenure, recency, overdue, s1, s0, v1, r: dict) -> pd.Series:
    lapsed = (overdue >= float(r["lapsed_overdue"])) & (recency >= float(r["lapsed_min_days"]))
    new = tenure < float(r["new_days"])
    has_prev = s0 > 0
    declining = (overdue >= float(r["declining_overdue"])) | (has_prev & (s1 < float(r["decline_ratio"]) * s0))
    growing = has_prev & (s1 >= float(r["grow_ratio"]) * s0) & (v1 >= 2)
    st = np.select([lapsed, new, declining, growing], [LAPSED, NEW, DECLINING, GROWING], default=MATURE)
    return pd.Series(st, index=tenure.index, dtype=object)


def features(prof: pd.DataFrame) -> pd.DataFrame:
    return prof[COLS].astype(float)


def distribution(prof: pd.DataFrame) -> dict:
    if prof.empty:
        return {}
    c = prof["stage"].value_counts()
    return {s: int(c.get(s, 0)) for s in ORDER}


def transitions(before: pd.DataFrame, after: pd.DataFrame) -> pd.DataFrame:
    both = before.index.intersection(after.index)
    t = pd.crosstab(before.loc[both, "stage"], after.loc[both, "stage"])
    return t.reindex(index=ORDER, columns=ORDER, fill_value=0)


def validity(prof: pd.DataFrame, future_buyers) -> dict:
    if prof.empty:
        return {}
    bought = prof.index.isin(set(map(str, future_buyers)))
    rate = pd.Series(bought, index=prof.index).groupby(prof["stage"]).mean()
    out = {s: float(rate[s]) for s in ORDER if s in rate}
    seq = [out[s] for s in (MATURE, DECLINING, LAPSED) if s in out]
    return {"return_rate": out, "ordered": bool(len(seq) == 3 and seq[0] > seq[1] > seq[2])}
