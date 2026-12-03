from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from hp.domain.demand.holidays import week_flags


def _features(y: np.ndarray, t: int, h: int, flags: np.ndarray, woy: int) -> list[float]:
    scale = max(float(y[max(t - 8, 0):t].mean()), 1e-6)
    lag = lambda k: y[t - k] / scale if t - k >= 0 else 1.0
    return [h, lag(1), lag(2), lag(4), lag(52 - h + 1) if t - 52 + h - 1 >= 0 else 1.0,
            float(y[max(t - 4, 0):t].mean()) / scale, woy, *flags]


def _rows(series: list[pd.Series], horizon: int, min_origin: int = 60):
    X, Y = [], []
    for s in series:
        y = s.to_numpy(float)
        flags = week_flags(s.index)
        for t in range(min_origin, len(y) - horizon + 1, 2):
            scale = max(float(y[t - 8:t].mean()), 1e-6)
            for h in range(1, horizon + 1):
                w = s.index[t + h - 1]
                X.append(_features(y, t, h, flags[t + h - 1], int(w.isocalendar().week)))
                Y.append(y[t + h - 1] / scale)
    return np.array(X), np.array(Y)


def fit(series: list[pd.Series], horizon: int, seed: int = 7):
    X, Y = _rows(series, horizon)
    if len(Y) < 200:
        return None
    return HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=15, random_state=seed).fit(X, Y)


def predict(model, s: pd.Series, horizon: int) -> np.ndarray:
    y = s.to_numpy(float)
    t = len(y)
    scale = max(float(y[max(t - 8, 0):t].mean()), 1e-6)
    future = pd.DatetimeIndex([s.index.max() + pd.Timedelta(days=7 * (h + 1)) for h in range(horizon)])
    flags = week_flags(future)
    X = np.array([_features(y, t, h + 1, flags[h], int(future[h].isocalendar().week)) for h in range(horizon)])
    return np.clip(model.predict(X) * scale, 0.0, None)
