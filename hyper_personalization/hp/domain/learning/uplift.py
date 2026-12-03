from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.learning.effects import net


def design(df: pd.DataFrame, segments: list[str]) -> np.ndarray:
    x = df["x"].astype(float).clip(lower=0).to_numpy()
    seg = np.column_stack([(df["segment"].astype(str) == s).to_numpy(float) for s in segments]) if segments else \
        np.empty((len(df), 0))
    return np.column_stack([np.ones(len(df)), np.log1p(x), x / max(x.mean(), 1.0), seg])


def _ridge(X: np.ndarray, y: np.ndarray, alpha: float) -> np.ndarray:
    reg = alpha * np.eye(X.shape[1])
    reg[0, 0] = 0.0
    return np.linalg.solve(X.T @ X + reg, X.T @ y)


def t_learner(train: pd.DataFrame, alpha: float = 10.0) -> dict:
    segs = sorted(train["segment"].astype(str).unique())
    X, y, z = design(train, segs), net(train).to_numpy(float), train["z_offer"].to_numpy(int)
    return {"segments": segs, "b1": _ridge(X[z == 1], y[z == 1], alpha), "b0": _ridge(X[z == 0], y[z == 0], alpha)}


def predict(model: dict, df: pd.DataFrame) -> np.ndarray:
    X = design(df, model["segments"])
    return X @ model["b1"] - X @ model["b0"]


def qini(score: np.ndarray, df: pd.DataFrame, points: int = 10) -> dict:
    order = np.argsort(-np.asarray(score), kind="stable")
    y, z = net(df).to_numpy(float)[order], df["z_offer"].to_numpy(int)[order]
    n = len(y)
    curve = [0.0]
    for q in range(1, points + 1):
        k = int(round(n * q / points))
        yt, zt = y[:k], z[:k]
        nt, nc = max(int((zt == 1).sum()), 1), max(int((zt == 0).sum()), 1)
        curve.append(float(yt[zt == 1].sum() - yt[zt == 0].sum() * nt / nc))
    total = curve[-1]
    random = [total * q / points for q in range(points + 1)]
    area = float(np.trapezoid(np.array(curve) - np.array(random), dx=1.0 / points))
    return {"curve": curve, "random": random, "coefficient": area}


def compare(df: pd.DataFrame, holdout_mask: np.ndarray, segment_score: dict, alpha: float = 10.0) -> dict:
    train, test = df[~holdout_mask], df[holdout_mask]
    if (train["z_offer"] == 1).sum() < 30 or (train["z_offer"] == 0).sum() < 30 or len(test) < 60:
        return {"available": False}
    m = t_learner(train, alpha)
    q_model = qini(predict(m, test), test)
    seg = test["segment"].astype(str).map(segment_score).fillna(0.0).to_numpy(float)
    q_seg = qini(seg, test)
    return {"available": True, "n_train": int(len(train)), "n_test": int(len(test)),
            "qini_model": q_model["coefficient"], "qini_segment": q_seg["coefficient"],
            "curve_model": q_model["curve"], "curve_segment": q_seg["curve"],
            "winner": "t_learner" if q_model["coefficient"] > q_seg["coefficient"] else "segment_table"}
