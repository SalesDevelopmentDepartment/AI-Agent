from __future__ import annotations

import math

import numpy as np
import pandas as pd

from hp.domain.customer import btyd
from hp.domain.customer.features import trips_table


def _trips(lines: pd.DataFrame, start, end) -> pd.DataFrame:
    w = lines[(lines["ts"] >= pd.Timestamp(start)) & (lines["ts"] < pd.Timestamp(end)) & lines["account_id"].notna()]
    return trips_table(w)


def _poisson_low_tail(k: np.ndarray, mu: np.ndarray) -> np.ndarray:
    out = np.empty(len(k))
    for i, (kk, m) in enumerate(zip(k.astype(int), mu)):
        term = math.exp(-m)
        total = term
        for j in range(1, kk + 1):
            term *= m / j
            total += term
        out[i] = min(total, 1.0)
    return out


def frequency_change(lines: pd.DataFrame, as_of, recent_days: int = 90, base_days: int = 275,
                     alpha: float = 0.05) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    start = as_of - pd.Timedelta(days=recent_days + base_days)
    t = _trips(lines, start, as_of)
    t["recent"] = t["ts"] >= as_of - pd.Timedelta(days=recent_days)
    g = t.groupby("account_id").agg(base=("recent", lambda s: int((~s).sum())), recent=("recent", "sum"),
                                    contribution=("contribution", "sum"), trips=("txn_id", "size"))
    g = g[g["base"] >= 4]
    expected = g["base"].to_numpy(float) * recent_days / base_days
    p = _poisson_low_tail(g["recent"].to_numpy(), expected)
    g["expected_recent"] = expected
    g["p_drop"] = p
    g["declining"] = p < alpha
    g["contribution_per_trip"] = g["contribution"] / g["trips"]
    return g.reset_index()


def value_forecast(lines: pd.DataFrame, as_of, horizon_days: int = 90, history_days: int = 365,
                   shrink_trips: float = 4.0) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    t = _trips(lines, as_of - pd.Timedelta(days=history_days), as_of)
    t["recent"] = t["ts"] >= as_of - pd.Timedelta(days=horizon_days)
    g = t.groupby("account_id").agg(trips=("txn_id", "size"), recent=("recent", "sum"),
                                    contribution=("contribution", "sum"), last=("ts", "max"))
    pop_rate = float(g["trips"].sum()) / max(len(g), 1) / history_days
    rate = (0.5 * g["trips"] / history_days + 0.5 * g["recent"] / horizon_days)
    rate = (rate * history_days + pop_rate * shrink_trips) / (history_days + shrink_trips)
    gap = (as_of - g["last"]).dt.days.to_numpy(float)
    alive = np.exp(-np.clip(gap - 2.0 / rate.clip(lower=1e-6), 0, None) * rate)
    per_trip = g["contribution"] / g["trips"]
    g["value_forecast"] = rate * horizon_days * alive * per_trip
    g["naive_forecast"] = t[t["recent"]].groupby("account_id")["contribution"].sum().reindex(g.index).fillna(0.0)
    g["p_alive"] = alive
    return g.reset_index()


def backtest(lines: pd.DataFrame, as_of, horizon_days: int = 90) -> dict:
    t = pd.Timestamp(as_of) - pd.Timedelta(days=horizon_days)
    f = value_forecast(lines, t, horizon_days)
    actual = _trips(lines, t, as_of).groupby("account_id")["contribution"].sum()
    f["actual"] = f["account_id"].map(actual).fillna(0.0)
    if f.empty:
        return {"available": False}
    b = btyd.forecast(lines, t, horizon_days).set_index("account_id")
    f["bgnbd_forecast"] = f["account_id"].map(b["value_bgnbd"]).fillna(f["value_forecast"])
    tot = float(f["actual"].abs().sum()) or 1.0
    scores = {k: float((f[c] - f["actual"]).abs().sum() / tot)
              for k, c in (("model", "value_forecast"), ("naive", "naive_forecast"), ("bgnbd", "bgnbd_forecast"))}
    best = min(("model", "bgnbd"), key=scores.get)
    top = f.nlargest(max(len(f) // 5, 1), "bgnbd_forecast" if best == "bgnbd" else "value_forecast")
    return {"available": True, "as_of": str(t.date()), "horizon_days": horizon_days, "members": int(len(f)),
            "wape_model": scores["model"], "wape_naive": scores["naive"], "wape_bgnbd": scores["bgnbd"],
            "best": best, "bgnbd_params": {k: float(v) for k, v in b.attrs["params"]["bgnbd"].items()},
            "top20_share_actual": float(top["actual"].sum() / max(f["actual"].sum(), 1e-9))}
