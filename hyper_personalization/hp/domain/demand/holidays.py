from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.shared.calendar import ramadan_periods

NAMES = ["ramadan_share", "pre_eid", "eid_week", "year_end"]


def week_flags(weeks) -> np.ndarray:
    weeks = pd.DatetimeIndex(weeks)
    out = np.zeros((len(weeks), len(NAMES)))
    for i, w in enumerate(weeks):
        days = pd.date_range(w, periods=7)
        for start, end, eid in ramadan_periods():
            out[i, 0] = max(out[i, 0], float(((days >= start) & (days <= end)).mean()))
            out[i, 1] = max(out[i, 1], float(eid - pd.Timedelta(days=14) <= w < eid - pd.Timedelta(days=6)))
            out[i, 2] = max(out[i, 2], float(w <= eid < w + pd.Timedelta(days=7) or w <= eid + pd.Timedelta(days=3) < w + pd.Timedelta(days=7)))
        out[i, 3] = float((w.month == 12 and w.day >= 18) or (w.month == 1 and w.day <= 3))
    return out


def ridge_holiday(s: pd.Series, horizon: int, alpha: float = 1.0) -> np.ndarray:
    y = s.to_numpy(float)
    if len(y) < 60:
        return np.repeat(float(s.iloc[-4:].mean()) if len(s) else 0.0, horizon)
    future = pd.DatetimeIndex([s.index.max() + pd.Timedelta(days=7 * (h + 1)) for h in range(horizon)])
    flags = week_flags(s.index.append(future))

    def row(hist, t):
        lags = [hist[t - lag] if t - lag >= 0 else hist[max(t - 1, 0)] for lag in (1, 2, 4, 52)]
        return np.concatenate([[1.0], lags, flags[t]])

    X = np.array([row(y, t) for t in range(52, len(y))])
    reg = alpha * np.eye(X.shape[1])
    reg[0, 0] = 0.0
    beta = np.linalg.solve(X.T @ X + reg, X.T @ y[52:])
    hist, out = list(y), []
    for _ in range(horizon):
        pred = max(float(row(np.array(hist), len(hist)) @ beta), 0.0)
        out.append(pred)
        hist.append(pred)
    return np.array(out)
