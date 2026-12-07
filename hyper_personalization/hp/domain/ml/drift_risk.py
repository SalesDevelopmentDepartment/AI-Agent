from __future__ import annotations

import pandas as pd

from hp.domain.ml import return_propensity as rp

FEATURES = rp.FEATURES


def active(fr: pd.DataFrame, r: dict) -> pd.Series:
    return (fr["trips_365"] >= float(r["min_trips_365"])) & (fr["days_since_last"] < float(r["min_lapse_days"]))


def training(lines: pd.DataFrame, as_of, r: dict, treated=None) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    h = int(r["horizon_days"])
    parts = []
    for k in range(int(r["train_origins"])):
        o = as_of - pd.Timedelta(days=h + k * int(r["origin_step_days"]))
        fr = rp.frame(lines, o, float(r["shrink_k"]))
        fr = fr[active(fr, r)]
        if treated is not None:
            fr = fr[~fr.index.isin(treated(o, o + pd.Timedelta(days=h)))]
        if fr.empty:
            continue
        later = rp.frame(lines, o + pd.Timedelta(days=h), float(r["shrink_k"]))
        gone = set(later.index[rp.lapsed(later, r)])
        parts.append(fr.assign(y=fr.index.isin(gone).astype(int), origin=k))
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
