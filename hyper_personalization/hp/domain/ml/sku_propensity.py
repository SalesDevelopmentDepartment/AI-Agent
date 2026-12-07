from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss, roc_auc_score

from hp.domain.customer.features import account_features
from hp.domain.targeting import sku_personal

FEATURES = ["n_sku_days", "affinity", "interval_shrunk", "days_since_last_sku", "overdue_ratio", "gap_cv",
            "recent_share", "recency_days", "tenure_days", "trips_90", "trips_365", "sales_365", "avg_basket_365",
            "unit_price", "sku_margin", "month"]
SEED = 7


def _gaps(lines: pd.DataFrame, fav: pd.DataFrame, as_of, lookback_days: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    w = sku_personal.pair_lines(lines[lines["qty"] > 0], fav[["account_id", "sku"]],
                                as_of - pd.Timedelta(days=lookback_days), as_of)
    d = w[["account_id", "sku", "date"]].assign(account_id=w["account_id"].astype(str)).drop_duplicates()
    d = d.sort_values(["account_id", "date"])
    d["gap"] = d.groupby("account_id")["date"].diff().dt.days
    g = d.groupby("account_id")["gap"].agg(["mean", "std"])
    recent = d[d["date"] >= as_of - pd.Timedelta(days=90)].groupby("account_id").size()
    total = d.groupby("account_id").size()
    return pd.DataFrame({"gap_cv": (g["std"] / g["mean"].where(g["mean"] > 0)).fillna(0.0),
                         "recent_share": (recent.reindex(total.index, fill_value=0) / total).fillna(0.0)})


def features(lines: pd.DataFrame, fav: pd.DataFrame, as_of, lookback_days: int = 365) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    f = fav.assign(account_id=fav["account_id"].astype(str), sku=fav["sku"].astype(str)).set_index("account_id")
    acct = account_features(lines, as_of)
    acct = acct.set_index(acct["account_id"].astype(str)).drop(columns="account_id")
    econ = sku_personal.economics(lines, as_of, f["sku"].unique(), lookback_days)
    out = f.join(_gaps(lines, fav, as_of, lookback_days)).join(acct)
    out["unit_price"] = out["sku"].map(econ["unit_price"]).astype(float)
    out["sku_margin"] = out["sku"].map(econ["margin"]).astype(float)
    out["month"] = float(as_of.month)
    for c in FEATURES:
        if c not in out:
            out[c] = np.nan
    return out[["sku"] + FEATURES].astype({c: float for c in FEATURES})


def label(lines: pd.DataFrame, fav: pd.DataFrame, start, horizon_days: int) -> pd.Series:
    start = pd.Timestamp(start)
    w = sku_personal.pair_lines(lines[lines["qty"] > 0], fav[["account_id", "sku"]], start,
                                start + pd.Timedelta(days=horizon_days))
    bought = set(w["account_id"].astype(str))
    ids = fav["account_id"].astype(str)
    return pd.Series(ids.isin(bought).astype(int).to_numpy(), index=ids.to_numpy())


def training(lines: pd.DataFrame, as_of, horizon_days: int, origins: int, step_days: int, min_sku_days: int,
             shrink_k: float, max_rows: int, lookback_days: int = 365) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    parts = []
    for k in range(int(origins)):
        o = as_of - pd.Timedelta(days=int(horizon_days) + k * int(step_days))
        fav = sku_personal.favorite(lines, o, lookback_days, shrink_k)
        fav = fav[fav["n_sku_days"] >= int(min_sku_days)]
        if fav.empty:
            continue
        x = features(lines, fav, o, lookback_days)
        x["y"] = label(lines, fav, o, horizon_days).reindex(x.index).to_numpy()
        parts.append(x.assign(origin=k))
    if not parts:
        return pd.DataFrame(columns=["sku"] + FEATURES + ["y", "origin"])
    df = pd.concat(parts)
    if len(df) > int(max_rows):
        df = df.sample(int(max_rows), random_state=SEED)
    return df


def fit(df: pd.DataFrame, cols: list[str] = FEATURES) -> HistGradientBoostingClassifier:
    m = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.08, max_leaf_nodes=31, l2_regularization=1.0,
                                       random_state=SEED)
    return m.fit(df[cols].to_numpy(float), df["y"].to_numpy(int))


def predict(model, x: pd.DataFrame, cols: list[str] = FEATURES) -> np.ndarray:
    cols = getattr(model, "hp_cols", None) or cols
    return model.predict_proba(x[cols].to_numpy(float))[:, 1]


def validate(df: pd.DataFrame, cols: list[str] = FEATURES) -> dict:
    if df.empty or df["origin"].nunique() < 2:
        return {"ok": False, "reason": "riwayat kurang dari dua titik latih"}
    test, train = df[df["origin"] == 0], df[df["origin"] > 0]
    if train["y"].nunique() < 2 or test["y"].nunique() < 2:
        return {"ok": False, "reason": "label hanya satu kelas"}
    p = predict(fit(train, cols), test, cols)
    y = test["y"].to_numpy(int)
    base = float(y.mean())
    return {"ok": True, "auc": float(roc_auc_score(y, p)), "brier": float(brier_score_loss(y, p)),
            "brier_base": float(brier_score_loss(y, np.full(len(y), base))), "base_rate": base,
            "n_train": int(len(train)), "n_test": int(len(test))}
