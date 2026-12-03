from __future__ import annotations

import pandas as pd

from hp.domain.targeting import policy

PROGRAM = "discovery"
ALREADY_BUYS = "already_buys_category"


def is_discovery(cfg: dict) -> bool:
    return cfg.get("program") == PROGRAM


def eligibility(accounts: pd.DataFrame, acct_feats: pd.DataFrame, store_sku: pd.DataFrame, offer_skus: list[str],
                cfg: dict, target: pd.DataFrame) -> pd.DataFrame:
    elig = policy.eligibility(accounts, acct_feats, store_sku, offer_skus, cfg)
    share = elig["account_id"].map(target.set_index("account_id")["affinity"]).fillna(0.0).to_numpy(float)
    hit = elig["eligible"].to_numpy(bool) & (share > float(cfg["max_category_share"]))
    elig.loc[hit, "eligible"] = False
    elig.loc[hit, "ineligible_reason"] = ALREADY_BUYS
    return elig


def score_frame(target: pd.DataFrame, score: pd.Series, full_gain_ratio: float) -> pd.DataFrame:
    df = target[["account_id", "interval_shrunk"]].copy()
    df["affinity"] = df["account_id"].map(score).fillna(0.0)
    df["overdue_ratio"] = float(full_gain_ratio)
    return df
