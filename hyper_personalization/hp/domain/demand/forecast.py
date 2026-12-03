from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.demand import gbm
from hp.domain.demand.holidays import ridge_holiday

LAGS = (1, 2, 4, 52)


def weekly(lines: pd.DataFrame, as_of, keys=("category", "store_id")) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["ts"] < as_of) & (lines["qty"] > 0) & lines["category"].notna()]
    w = w.assign(week=w["ts"].dt.to_period("W").dt.start_time)
    last_full = (as_of - pd.Timedelta(days=as_of.day_of_week + 7)).normalize()
    w = w[w["week"] <= last_full]
    g = w.groupby([*keys, "week"])["qty"].sum().rename("units").reset_index()
    full = g.set_index([*keys, "week"])["units"].unstack(fill_value=0.0).stack().rename("units").reset_index()
    return full.sort_values([*keys, "week"]).reset_index(drop=True)


def _series(df: pd.DataFrame, keys) -> dict:
    return {k: g.set_index("week")["units"].astype(float) for k, g in df.groupby(list(keys))}


def seasonal_naive(s: pd.Series, horizon: int) -> np.ndarray:
    if len(s) < 52:
        return np.repeat(s.iloc[-4:].mean() if len(s) else 0.0, horizon)
    return np.array([s.iloc[-52 + (h % 52)] for h in range(horizon)], dtype=float)


def moving_average(s: pd.Series, horizon: int, window: int = 4) -> np.ndarray:
    return np.repeat(float(s.iloc[-window:].mean()) if len(s) else 0.0, horizon)


def _design(y: np.ndarray, t: int) -> np.ndarray:
    return np.array([1.0] + [y[t - lag] if t - lag >= 0 else y[max(t - 1, 0)] for lag in LAGS])


def ridge(s: pd.Series, horizon: int, alpha: float = 1.0) -> np.ndarray:
    y = s.to_numpy(float)
    if len(y) < 60:
        return moving_average(s, horizon)
    rows = range(52, len(y))
    X = np.array([_design(y, t) for t in rows])
    target = y[52:]
    beta = np.linalg.solve(X.T @ X + alpha * np.eye(X.shape[1]), X.T @ target)
    hist = list(y)
    out = []
    for _ in range(horizon):
        pred = max(float(_design(np.array(hist), len(hist)) @ beta), 0.0)
        out.append(pred)
        hist.append(pred)
    return np.array(out)


METHODS = {"seasonal_naive": seasonal_naive, "moving_average": moving_average, "ridge_lag": ridge,
           "ridge_holiday": ridge_holiday}
GBM = "gbm"


def wape(actual: np.ndarray, pred: np.ndarray) -> float:
    total = float(np.abs(actual).sum())
    return float(np.abs(actual - pred).sum() / total) if total > 0 else float("nan")


def backtest(df: pd.DataFrame, keys=("category", "store_id"), horizon: int = 8, use_gbm: bool = True) -> dict:
    series = [s for s in _series(df, keys).values() if len(s) > horizon + 8]
    if not series:
        return {"available": False}
    model = gbm.fit([s.iloc[:-horizon] for s in series], horizon) if use_gbm else None
    actual, preds = [], {m: [] for m in [*METHODS, *([GBM] if model is not None else [])]}
    for s in series:
        train, test = s.iloc[:-horizon], s.iloc[-horizon:].to_numpy(float)
        actual.append(test)
        for m, f in METHODS.items():
            preds[m].append(f(train, horizon))
        if model is not None:
            preds[GBM].append(gbm.predict(model, train, horizon))
    a = np.concatenate(actual)
    scores = {m: wape(a, np.concatenate(p)) for m, p in preds.items()}
    return {"available": True, "series": len(actual), "horizon_weeks": horizon, "wape": scores,
            "best": min(scores, key=lambda m: scores[m])}


def forecast(df: pd.DataFrame, method: str, keys=("category", "store_id"), horizon: int = 4) -> pd.DataFrame:
    series = _series(df, keys)
    if method == GBM:
        model = gbm.fit(list(series.values()), horizon)
        f = (lambda s, h: gbm.predict(model, s, h)) if model is not None else moving_average
    else:
        f = METHODS[method]
    rows = []
    for k, s in series.items():
        start = s.index.max() + pd.Timedelta(days=7)
        for h, v in enumerate(f(s, horizon)):
            rows.append({**dict(zip(keys, k if isinstance(k, tuple) else (k,))),
                         "week": start + pd.Timedelta(days=7 * h), "units_forecast": round(float(v), 1)})
    return pd.DataFrame(rows)
