from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.ml import return_propensity as rp

FEATURES = ["overdue_ratio", "interval_shrunk", "gap_cv", "n_gaps", "trips_365", "contribution_365", "recent_share",
            "trend", "treated"]
GRID = (1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0)
TREATED_LOOKBACK_DAYS = 60


def regular(fr: pd.DataFrame, r: dict) -> pd.Series:
    return (fr["gap_cv"] < float(r["cv_max"])) & (fr["n_gaps"] >= float(r["min_gaps"]))


def gate(prev: dict | None, share: float, n: int, r: dict) -> dict:
    prev = prev or {}
    awake, low = bool(prev.get("awake")), int(prev.get("low_streak") or 0)
    if not awake and share >= float(r["wake_share"]) and n >= int(r["wake_min"]):
        awake, low = True, 0
    elif awake:
        low = low + 1 if share < float(r["sleep_share"]) else 0
        if low >= int(r["sleep_cycles"]):
            awake, low = False, 0
    return {"awake": awake, "low_streak": low, "share": float(share), "n_regular": int(n)}


def training(lines: pd.DataFrame, as_of, r: dict, treated=None) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    p = int(r["period_days"])
    parts = []
    for k in range(int(r["origins"])):
        o = as_of - pd.Timedelta(days=p + k * int(r["step_days"]))
        fr = rp.frame(lines, o, float(r["shrink_k"]))
        fr = fr[(fr["trips_365"] >= float(r["min_trips_365"])) & (fr["overdue_ratio"] >= 0.75)
                & (fr["days_since_last"] <= float(r["max_lapse_days"]))]
        if fr.empty:
            continue
        hit = treated(o - pd.Timedelta(days=TREATED_LOOKBACK_DAYS), o + pd.Timedelta(days=p)) if treated else set()
        fr = fr.assign(treated=fr.index.isin(hit).astype(float))
        parts.append(fr.assign(y=rp.returned(lines, fr.index, o, p).to_numpy(), origin=k))
    if not parts:
        return pd.DataFrame(columns=FEATURES + ["y", "origin"])
    df = pd.concat(parts)
    return df.sample(int(r["max_train_rows"]), random_state=rp.SEED) if len(df) > int(r["max_train_rows"]) else df


def fit(df: pd.DataFrame):
    return rp.fit(df, FEATURES)


def validate(df: pd.DataFrame, min_auc: float) -> dict:
    natural = df[df["treated"] == 0] if "treated" in df else df
    v = rp.validate(natural, FEATURES)
    if v.get("ok"):
        v["ok"] = bool(v["auc"] >= float(min_auc) and v["brier"] < v["brier_base"])
        if not v["ok"]:
            v["reason"] = f"AUC {v['auc']:.3f} atau Brier belum lebih baik dari dasar"
    return v


def curve(model, x: pd.DataFrame) -> np.ndarray:
    rows = []
    for g in GRID:
        rows.append(rp.predict(model, x.assign(overdue_ratio=g, treated=0.0), FEATURES))
    return np.column_stack(rows) if rows else np.empty((len(x), 0))


def due(model, x: pd.DataFrame, r: dict) -> pd.DataFrame:
    if x.empty:
        return pd.DataFrame(columns=["sharp", "drop_ratio", "send_ratio", "due"])
    c = curve(model, x)
    drop = c <= float(r["drop_ratio"]) * c[:, [0]]
    sharp = drop.any(axis=1)
    first = np.where(sharp, np.argmax(drop, axis=1), len(GRID) - 1)
    at = np.asarray(GRID, dtype=float)[first]
    send = at - float(r["period_days"]) / x["interval_shrunk"].clip(lower=1.0).to_numpy()
    now = x["overdue_ratio"].to_numpy(float)
    ok = sharp & (now >= np.maximum(send, 1.0)) & (now < at) & (x["days_since_last"].to_numpy(float) >= 7)
    return pd.DataFrame({"sharp": sharp, "drop_ratio": np.where(sharp, at, np.nan), "send_ratio": send, "due": ok},
                        index=x.index)
