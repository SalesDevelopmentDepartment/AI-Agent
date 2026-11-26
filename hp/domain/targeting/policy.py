from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from hp.domain.experiment.randomization import hmac_uniform


def policy_version(targeting_cfg: dict) -> str:
    h = hashlib.sha256(json.dumps(targeting_cfg, sort_keys=True).encode()).hexdigest()[:10]
    return f"{targeting_cfg.get('policy_name', 'TP-v1')}+{h}"


def overdue_gain(r, ramp_start: float, full_from: float, full_to: float, decay_scale: float) -> np.ndarray:
    r = np.asarray(r, dtype=float)
    g = np.where(r < ramp_start, 0.0,
                 np.where(r < full_from, (r - ramp_start) / (full_from - ramp_start),
                          np.where(r <= full_to, 1.0, np.exp(-(r - full_to) / decay_scale))))
    return np.nan_to_num(g, nan=0.0)


def eligibility(accounts: pd.DataFrame, acct_feats: pd.DataFrame, store_sku: pd.DataFrame,
                offer_skus: list[str], cfg: dict) -> pd.DataFrame:
    df = accounts.merge(acct_feats, on="account_id", how="left")
    for c in ("trips_365", "recency_days"):
        df[c] = df[c].fillna(0 if c == "trips_365" else 10 ** 6)
    stores_with_offer = set(store_sku.loc[store_sku["sku"].isin(offer_skus), "store_id"])
    rules = []
    if cfg.get("require_marketing_consent", True):
        rules.append(("no_marketing_consent", df["marketing_consent"]))
    if cfg.get("require_app_active", True):
        rules.append(("app_not_active", df["app_active"]))
    if cfg.get("require_push_reachable", False):
        rules.append(("push_not_reachable", df["push_opt_in"] & df["valid_device_token"]))
    rules.append(("too_few_trips_365", df["trips_365"] >= cfg.get("min_trips_365", 4)))
    rules.append(("inactive_recently", df["recency_days"] <= cfg.get("active_recency_days", 60)))
    rules.append(("home_store_lacks_offer_sku", df["home_store_id"].isin(stores_with_offer)))
    reason = pd.Series("", index=df.index, dtype=object)
    for name, ok in rules:
        reason = reason.where((reason != "") | ok.astype(bool), name)
    return pd.DataFrame({"account_id": df["account_id"], "household_id": df["household_id"],
                         "eligible": reason == "", "ineligible_reason": reason})


def score_and_select(elig: pd.DataFrame, cat_feats: pd.DataFrame, cfg: dict, secret: bytes,
                     experiment_id: str) -> pd.DataFrame:
    df = elig.merge(cat_feats, on="account_id", how="left")
    df["affinity"] = df["affinity"].fillna(0.0)
    og = cfg["overdue_gain"]
    df["gain"] = overdue_gain(df["overdue_ratio"], og["ramp_start"], og["full_from"], og["full_to"], og["decay_scale"])
    df["score"] = np.where(df["affinity"] >= cfg.get("min_affinity", 0.0), df["affinity"] * df["gain"], 0.0)
    df["s_flag"] = 0
    e = df[df["eligible"]].copy()
    n_sel = int(round(cfg["top_share"] * len(e)))
    e["_tb"] = hmac_uniform(e["account_id"].astype(str).to_numpy(), secret, f"{experiment_id}|tiebreak")
    e = e[e["score"] > 0].sort_values(["score", "_tb"], ascending=[False, True])
    df.loc[e.index[:n_sel], "s_flag"] = 1
    df.attrs["n_selected"] = int(min(n_sel, len(e)))
    df.attrs["n_target"] = n_sel
    return df.drop(columns=["gain"])
