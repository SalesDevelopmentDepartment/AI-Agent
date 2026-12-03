from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.customer.features import account_features, category_features
from hp.domain.targeting.policy import overdue_gain

FEATURES = ["affinity", "log_overdue", "log_days", "log_recency", "log_trips"]
GAIN = {"ramp_start": 0.8, "full_from": 2.0, "full_to": 4.0, "decay_scale": 4.0}


def frame(lines: pd.DataFrame, as_of, category: str, horizon_days: int = 28) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    cat, _ = category_features(lines, as_of, category)
    acct = account_features(lines, as_of)
    df = cat.merge(acct[["account_id", "recency_days", "trips_365"]], on="account_id", how="inner")
    df = df[df["trips_365"] >= 4].copy()
    fut = lines[(lines["category"] == category) & (lines["ts"] >= as_of)
                & (lines["ts"] < as_of + pd.Timedelta(days=horizon_days)) & (lines["qty"] > 0)]
    df["y"] = df["account_id"].isin(set(fut["account_id"])).astype(float)
    df["log_overdue"] = np.log1p(df["overdue_ratio"].fillna(10.0).clip(0, 10))
    df["log_days"] = np.log1p(df["n_cat_purchase_days"])
    df["log_recency"] = np.log1p(df["recency_days"].clip(0, 365))
    df["log_trips"] = np.log1p(df["trips_365"])
    df["baseline"] = df["affinity"] * overdue_gain(df["overdue_ratio"], **GAIN)
    return df.reset_index(drop=True)


def fit(df: pd.DataFrame, l2: float = 1.0, iters: int = 25) -> dict:
    X = df[FEATURES].to_numpy(float)
    mu, sd = X.mean(axis=0), X.std(axis=0) + 1e-9
    Z = np.column_stack([np.ones(len(X)), (X - mu) / sd])
    y = df["y"].to_numpy(float)
    w = np.zeros(Z.shape[1])
    reg = l2 * np.eye(Z.shape[1])
    reg[0, 0] = 0.0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-Z @ w))
        H = Z.T @ (Z * (p * (1 - p))[:, None]) + reg
        step = np.linalg.solve(H, Z.T @ (y - p) - reg @ w)
        w += step
        if np.abs(step).max() < 1e-6:
            break
    return {"w": w, "mu": mu, "sd": sd}


def predict(model: dict, df: pd.DataFrame) -> np.ndarray:
    Z = np.column_stack([np.ones(len(df)), (df[FEATURES].to_numpy(float) - model["mu"]) / model["sd"]])
    return 1 / (1 + np.exp(-Z @ model["w"]))


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def platt(z: np.ndarray, y: np.ndarray, l2: float = 1e-3, iters: int = 50) -> np.ndarray:
    Z = np.column_stack([np.ones(len(z)), z])
    w = np.array([0.0, 1.0])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-Z @ w))
        H = Z.T @ (Z * (p * (1 - p))[:, None]) + l2 * np.eye(2)
        step = np.linalg.solve(H, Z.T @ (y - p) - l2 * w)
        w += step
        if np.abs(step).max() < 1e-8:
            break
    return w


def calibrate(model: dict, df: pd.DataFrame) -> dict:
    return {**model, "calibration": platt(_logit(predict(model, df)), df["y"].to_numpy(float))}


def predict_calibrated(model: dict, df: pd.DataFrame) -> np.ndarray:
    p = predict(model, df)
    w = model.get("calibration")
    if w is None:
        return p
    return 1 / (1 + np.exp(-(w[0] + w[1] * _logit(p))))


def brier(y, p) -> float:
    return float(np.mean((np.asarray(p) - np.asarray(y)) ** 2))


def auc(y: np.ndarray, s: np.ndarray) -> float:
    y = np.asarray(y, dtype=bool)
    n1, n0 = int(y.sum()), int((~y).sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = pd.Series(s).rank().to_numpy()
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def backtest(lines: pd.DataFrame, as_of, category: str, horizon_days: int = 28) -> dict:
    t1 = pd.Timestamp(as_of) - pd.Timedelta(days=horizon_days)
    t0 = t1 - pd.Timedelta(days=horizon_days)
    train, test = frame(lines, t0, category, horizon_days), frame(lines, t1, category, horizon_days)
    if len(train) < 100 or train["y"].nunique() < 2 or test["y"].nunique() < 2:
        return {"category": category, "available": False}
    cut = int(len(train) * 0.7)
    m = calibrate(fit(train.iloc[:cut]), train.iloc[cut:])
    raw, cal = predict(m, test), predict_calibrated(m, test)
    return {"category": category, "available": True, "members": int(len(test)), "base_rate": float(test["y"].mean()),
            "auc_model": auc(test["y"], raw), "auc_baseline": auc(test["y"], test["baseline"]),
            "brier_raw": brier(test["y"], raw), "brier_calibrated": brier(test["y"], cal)}


def near_certain(lines: pd.DataFrame, as_of, category: str, threshold: float, horizon_days: int = 28) -> set:
    t0 = pd.Timestamp(as_of) - pd.Timedelta(days=horizon_days)
    train = frame(lines, t0, category, horizon_days)
    if len(train) < 100 or train["y"].nunique() < 2:
        return set()
    cut = int(len(train) * 0.7)
    m = calibrate(fit(train.iloc[:cut]), train.iloc[cut:])
    now = frame(lines, as_of, category, 0)
    return set(now.loc[predict_calibrated(m, now) > threshold, "account_id"].astype(str))
