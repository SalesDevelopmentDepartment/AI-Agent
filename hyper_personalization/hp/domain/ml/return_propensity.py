from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss, roc_auc_score

from hp.domain.customer.features import account_features, category_features

FEATURES = ["interval_shrunk", "days_since_last", "overdue_ratio", "gap_cv", "n_gaps", "recent_share", "trend",
            "recency_days", "tenure_days", "trips_90", "trips_365", "sales_365", "contribution_365", "avg_basket_365",
            "month"]
SEED = 7


def frame(lines: pd.DataFrame, as_of, shrink_k: float = 3.0) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    v, _ = category_features(lines, as_of, None, shrink_k)
    v = v.set_index(v["account_id"].astype(str)).drop(columns="account_id")
    acct = account_features(lines, as_of)
    acct = acct.set_index(acct["account_id"].astype(str)).drop(columns="account_id")
    h = lines[(lines["ts"] < as_of) & lines["account_id"].notna()]
    d = h[["account_id", "date"]].assign(account_id=h["account_id"].astype(str)).drop_duplicates()
    d = d.sort_values(["account_id", "date"])
    d["gap"] = d.groupby("account_id")["date"].diff().dt.days
    g = d.groupby("account_id")["gap"].agg(["mean", "std", "count"])
    recent = d[d["date"] >= as_of - pd.Timedelta(days=90)].groupby("account_id").size()
    total = d[d["date"] >= as_of - pd.Timedelta(days=365)].groupby("account_id").size()
    out = v.join(acct, how="inner")
    out["days_since_last"] = out["days_since_last_cat"]
    out["gap_cv"] = (g["std"] / g["mean"].where(g["mean"] > 0)).reindex(out.index).fillna(1.0)
    out["n_gaps"] = g["count"].reindex(out.index).fillna(0.0)
    out["recent_share"] = (recent.reindex(out.index, fill_value=0) / total.reindex(out.index)).fillna(0.0)
    out["trend"] = (out["sales_90"] / (out["sales_365"] / 4).where(out["sales_365"] > 0)).fillna(0.0)
    out["month"] = float(as_of.month)
    return out[FEATURES].astype(float)


def lapsed(fr: pd.DataFrame, r: dict) -> pd.Series:
    return ((fr["trips_365"] >= float(r["min_trips_365"])) & (fr["days_since_last"] >= float(r["min_lapse_days"]))
            & (fr["days_since_last"] <= float(r["max_lapse_days"])) & (fr["overdue_ratio"] >= float(r["min_lapse_ratio"])))


def returned(lines: pd.DataFrame, ids, start, days: int) -> pd.Series:
    start = pd.Timestamp(start)
    m = (lines["ts"] >= start) & (lines["ts"] < start + pd.Timedelta(days=int(days))) & lines["account_id"].notna()
    came = set(lines.loc[m, "account_id"].astype(str))
    idx = pd.Index(ids).astype(str)
    return pd.Series(idx.isin(came).astype(int), index=idx)


def training(lines: pd.DataFrame, as_of, r: dict, treated=None) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    h = int(r["horizon_days"])
    parts = []
    for k in range(int(r["train_origins"])):
        o = as_of - pd.Timedelta(days=h + k * int(r["origin_step_days"]))
        fr = frame(lines, o, float(r["shrink_k"]))
        fr = fr[lapsed(fr, r)]
        if treated is not None:
            fr = fr[~fr.index.isin(treated(o, o + pd.Timedelta(days=h)))]
        if fr.empty:
            continue
        parts.append(fr.assign(y=returned(lines, fr.index, o, h).to_numpy(), origin=k))
    if not parts:
        return pd.DataFrame(columns=FEATURES + ["y", "origin"])
    df = pd.concat(parts)
    return df.sample(int(r["max_train_rows"]), random_state=SEED) if len(df) > int(r["max_train_rows"]) else df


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
