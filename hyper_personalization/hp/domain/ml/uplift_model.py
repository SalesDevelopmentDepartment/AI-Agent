from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from hp.domain.ml.sku_propensity import FEATURES, SEED


def _reg() -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(max_iter=150, learning_rate=0.06, max_leaf_nodes=15, min_samples_leaf=40,
                                         l2_regularization=1.0, random_state=SEED)


def fit(df: pd.DataFrame, cols: list[str] = FEATURES) -> dict:
    t, c = df[df["z"] == 1], df[df["z"] == 0]
    return {"treated": _reg().fit(t[cols].to_numpy(float), t["net"].to_numpy(float)),
            "control": _reg().fit(c[cols].to_numpy(float), c["net"].to_numpy(float)), "cols": list(cols)}


def predict(model: dict, x: pd.DataFrame) -> np.ndarray:
    X = x[model.get("cols") or FEATURES].to_numpy(float)
    return model["treated"].predict(X) - model["control"].predict(X)


def _effect(g: pd.DataFrame) -> float:
    t, c = g.loc[g["z"] == 1, "net"], g.loc[g["z"] == 0, "net"]
    return float(t.mean() - c.mean()) if len(t) and len(c) else float("nan")


def validate(df: pd.DataFrame, fold: np.ndarray, min_per_arm: int, cols: list[str] = FEATURES) -> dict:
    n_t, n_c = int((df["z"] == 1).sum()), int((df["z"] == 0).sum())
    if min(n_t, n_c) < int(min_per_arm):
        return {"ok": False, "reason": f"data uji kurang (perlakuan {n_t:,}, kontrol {n_c:,}, minimal {min_per_arm:,})",
                "n_treated": n_t, "n_control": n_c}
    pred = np.full(len(df), np.nan)
    for k in (0, 1):
        tr, te = fold != k, fold == k
        pred[te] = predict(fit(df[tr], cols), df[te])
    d = df.assign(uplift=pred)
    top = d["uplift"] >= np.nanmedian(pred)
    hi, lo, overall = _effect(d[top]), _effect(d[~top]), _effect(d)
    ok = bool(np.isfinite(hi) and np.isfinite(lo) and hi > lo and hi > overall)
    return {"ok": ok, "reason": "" if ok else "model belum memisahkan member yang terdorong dari yang tidak",
            "top_half_effect": hi, "bottom_half_effect": lo, "overall_effect": overall,
            "n_treated": n_t, "n_control": n_c}
