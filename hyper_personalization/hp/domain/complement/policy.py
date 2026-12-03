from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.targeting import policy

PROGRAM = "complement"
NO_ANCHOR = "no_recent_anchor_purchase"
ALREADY_BUYS = "already_buys_complement"


def is_complement(cfg: dict) -> bool:
    return cfg.get("program") == PROGRAM


def anchor_of(cfg: dict) -> str:
    return (cfg.get("complement") or {})["anchor"]


def eligibility(accounts: pd.DataFrame, acct_feats: pd.DataFrame, store_sku: pd.DataFrame, offer_skus: list[str],
                cfg: dict, anchor: pd.DataFrame, comp: pd.DataFrame) -> pd.DataFrame:
    elig = policy.eligibility(accounts, acct_feats, store_sku, offer_skus, cfg)
    ids = elig["account_id"]
    since = ids.map(anchor.set_index("account_id")["days_since_last_cat"]).fillna(10 ** 6).to_numpy(float)
    share = ids.map(comp.set_index("account_id")["affinity"]).fillna(0.0).to_numpy(float)
    for reason, bad in ((NO_ANCHOR, since > float(cfg["anchor_days"])),
                        (ALREADY_BUYS, share > float(cfg["max_complement_share"]))):
        hit = elig["eligible"].to_numpy(bool) & bad
        elig.loc[hit, "eligible"] = False
        elig.loc[hit, "ineligible_reason"] = reason
    return elig


def score_frame(anchor: pd.DataFrame, comp: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    df = comp[["account_id", "interval_shrunk", "affinity"]].rename(columns={"affinity": "comp_share"})
    df = df.merge(anchor[["account_id", "affinity"]].rename(columns={"affinity": "anchor_share"}),
                  on="account_id", how="outer")
    cap = float(cfg["max_complement_share"]) or 1.0
    room = np.clip(1.0 - df["comp_share"].fillna(0.0) / cap, 0.0, 1.0)
    df["affinity"] = df["anchor_share"].fillna(0.0) * room
    df["overdue_ratio"] = float(cfg["full_gain_ratio"])
    return df[["account_id", "affinity", "overdue_ratio", "interval_shrunk"]]
