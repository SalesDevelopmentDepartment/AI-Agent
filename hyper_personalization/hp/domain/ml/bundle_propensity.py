from __future__ import annotations

import pandas as pd

from hp.domain.customer.features import account_features, category_features
from hp.domain.ml import return_propensity as rp

SIDE = ["affinity", "n_cat_purchase_days", "interval_shrunk", "days_since_last_cat", "overdue_ratio"]
FEATURES = ([f"a_{c}" for c in SIDE] + [f"c_{c}" for c in SIDE]
            + ["anchor_trips", "together", "together_rate", "days_since_together", "recency_days", "tenure_days",
               "trips_90", "trips_365", "sales_365", "avg_basket_365", "month"])
NEVER = 10 ** 4


def _baskets(lines: pd.DataFrame, start, end, anchor: str, comp: str) -> pd.DataFrame:
    w = lines[(lines["ts"] >= start) & (lines["ts"] < end) & lines["account_id"].notna() & (lines["qty"] > 0)
              & lines["category"].isin([anchor, comp])]
    f = w.assign(a=w["category"] == anchor, b=w["category"] == comp, account_id=w["account_id"].astype(str))
    return f.groupby(["account_id", "txn_id"]).agg(a=("a", "any"), b=("b", "any"), ts=("ts", "min")).reset_index()


def frame(lines: pd.DataFrame, as_of, anchor: str, comp: str, shrink_k: float = 3.0,
          lookback_days: int = 365) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    parts = []
    for p, cat in (("a_", anchor), ("c_", comp)):
        f, _ = category_features(lines, as_of, cat, shrink_k, lookback_days)
        f = f.set_index(f["account_id"].astype(str))[SIDE]
        parts.append(f.add_prefix(p))
    out = parts[0].join(parts[1], how="inner")
    acct = account_features(lines, as_of)
    acct = acct.set_index(acct["account_id"].astype(str)).drop(columns="account_id")
    out = out.join(acct, how="inner")
    b = _baskets(lines, as_of - pd.Timedelta(days=lookback_days), as_of, anchor, comp)
    b = b[b["a"]]
    g = b.groupby("account_id")
    out["anchor_trips"] = g.size().reindex(out.index).fillna(0.0)
    out["together"] = g["b"].sum().reindex(out.index).fillna(0.0)
    out["together_rate"] = (out["together"] / out["anchor_trips"].where(out["anchor_trips"] > 0)).fillna(0.0)
    last = b[b["b"]].groupby("account_id")["ts"].max().reindex(out.index)
    out["days_since_together"] = (as_of - last).dt.days.fillna(NEVER)
    out["month"] = float(as_of.month)
    return out[FEATURES].astype(float)


def candidates(fr: pd.DataFrame, r: dict) -> pd.Series:
    return (fr["trips_365"] >= float(r["min_trips_365"])) & (fr["anchor_trips"] > 0) & (fr["c_affinity"] > 0)


def bought_together(lines: pd.DataFrame, ids, start, days: int, anchor: str, comp: str) -> pd.Series:
    start = pd.Timestamp(start)
    b = _baskets(lines, start, start + pd.Timedelta(days=int(days)), anchor, comp)
    hit = set(b.loc[b["a"] & b["b"], "account_id"])
    idx = pd.Index(ids).astype(str)
    return pd.Series(idx.isin(hit).astype(int), index=idx)


def training(lines: pd.DataFrame, as_of, anchor: str, comp: str, r: dict, treated=None) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    h = int(r["horizon_days"])
    parts = []
    for k in range(int(r["train_origins"])):
        o = as_of - pd.Timedelta(days=h + k * int(r["origin_step_days"]))
        fr = frame(lines, o, anchor, comp, float(r["shrink_k"]), int(r["lookback_days"]))
        fr = fr[candidates(fr, r)]
        if treated is not None:
            fr = fr[~fr.index.isin(treated(o, o + pd.Timedelta(days=h)))]
        if fr.empty:
            continue
        parts.append(fr.assign(y=bought_together(lines, fr.index, o, h, anchor, comp).to_numpy(), origin=k))
    if not parts:
        return pd.DataFrame(columns=FEATURES + ["y", "origin"])
    df = pd.concat(parts)
    return df.sample(int(r["max_train_rows"]), random_state=rp.SEED) if len(df) > int(r["max_train_rows"]) else df


def fit(df: pd.DataFrame):
    return rp.fit(df, FEATURES)


def predict(model, x: pd.DataFrame):
    return rp.predict(model, x, FEATURES)


def validate(df: pd.DataFrame) -> dict:
    return rp.validate(df, FEATURES)
