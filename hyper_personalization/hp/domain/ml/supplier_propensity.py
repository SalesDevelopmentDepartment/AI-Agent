from __future__ import annotations

import pandas as pd

from hp.domain.customer.features import account_features
from hp.domain.ml import return_propensity as rp
from hp.domain.supplier import sku_promo
from hp.domain.targeting.sku_personal import pair_lines

FEATURES = ["n_sku_days", "affinity", "interval_shrunk", "days_since_last_sku", "overdue_ratio", "existing",
            "unit_price", "margin_after", "discount_pct", "recency_days", "tenure_days", "trips_90", "trips_365",
            "sales_365", "avg_basket_365", "month"]


def features(lines: pd.DataFrame, frame: pd.DataFrame, t: pd.DataFrame, as_of) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    f = frame.assign(account_id=frame["account_id"].astype(str)).set_index("account_id")
    acct = account_features(lines, as_of)
    acct = acct.set_index(acct["account_id"].astype(str)).drop(columns="account_id")
    out = f.join(acct, how="left")
    out["existing"] = (out["source"] == sku_promo.EXISTING).astype(float)
    for c in ("unit_price", "margin_after", "discount_pct"):
        out[c] = out["sku"].map(t[c]).astype(float)
    out["month"] = float(as_of.month)
    return out[["sku"] + FEATURES].astype({c: float for c in FEATURES})


def label(lines: pd.DataFrame, frame: pd.DataFrame, start, days: int) -> pd.Series:
    start = pd.Timestamp(start)
    w = pair_lines(lines[lines["qty"] > 0], frame[["account_id", "sku"]], start, start + pd.Timedelta(days=int(days)))
    hit = set(w["account_id"].astype(str))
    ids = frame["account_id"].astype(str)
    return pd.Series(ids.isin(hit).astype(int).to_numpy(), index=ids.to_numpy())


def candidates(lines: pd.DataFrame, as_of, promo: dict, products: pd.DataFrame, r: dict) -> tuple:
    t = sku_promo.terms(lines, as_of, promo, products, float(r["min_margin"]), int(r["lookback_days"]))
    fr = sku_promo.assign(lines, as_of, t, int(r["lookback_days"]), float(r["shrink_k"]))
    return t, fr[fr["reason"] == ""]


def training(lines: pd.DataFrame, as_of, promo: dict, products: pd.DataFrame, r: dict, treated=None) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    h = int(r["horizon_days"])
    parts = []
    for k in range(int(r["train_origins"])):
        o = as_of - pd.Timedelta(days=h + k * int(r["origin_step_days"]))
        t, fr = candidates(lines, o, promo, products, r)
        if treated is not None and len(fr):
            fr = fr[~fr["account_id"].astype(str).isin(treated(o, o + pd.Timedelta(days=h)))]
        if fr.empty:
            continue
        x = features(lines, fr, t, o)
        parts.append(x.assign(y=label(lines, fr, o, h).reindex(x.index).to_numpy(), origin=k))
    if not parts:
        return pd.DataFrame(columns=["sku"] + FEATURES + ["y", "origin"])
    df = pd.concat(parts)
    return df.sample(int(r["max_train_rows"]), random_state=rp.SEED) if len(df) > int(r["max_train_rows"]) else df


def fit(df: pd.DataFrame):
    return rp.fit(df, FEATURES)


def predict(model, x: pd.DataFrame):
    return rp.predict(model, x, FEATURES)


def validate(df: pd.DataFrame) -> dict:
    return rp.validate(df, FEATURES)
