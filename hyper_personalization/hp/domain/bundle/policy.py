from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.targeting import policy

PROGRAM = "bundle"
NO_ANCHOR = "no_recent_anchor_purchase"
NO_COMPLEMENT = "never_buys_complement"
ALREADY_TOGETHER = "already_buys_together"


def is_bundle(cfg: dict) -> bool:
    return cfg.get("program") == PROGRAM


def anchor_of(cfg: dict) -> str:
    return (cfg.get("bundle") or {})["anchor"]


def together_rate(lines: pd.DataFrame, as_of, anchor: str, comp: str, lookback_days: int = 365) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
              & lines["account_id"].notna() & (lines["qty"] > 0) & lines["category"].isin([anchor, comp])]
    flags = w.assign(a=w["category"] == anchor, b=w["category"] == comp).groupby(["account_id", "txn_id"])[["a", "b"]].any()
    flags = flags[flags["a"]]
    out = flags.groupby(level=0).agg(anchor_trips=("a", "size"), together=("b", "sum"))
    out["together_rate"] = out["together"] / out["anchor_trips"]
    return out.reset_index()


def eligibility(accounts: pd.DataFrame, acct_feats: pd.DataFrame, store_sku: pd.DataFrame, offer_skus: list[str],
                cfg: dict, anchor: pd.DataFrame, comp: pd.DataFrame, rate: pd.DataFrame) -> pd.DataFrame:
    elig = policy.eligibility(accounts, acct_feats, store_sku, offer_skus, cfg)
    ids = elig["account_id"]
    since = ids.map(anchor.set_index("account_id")["days_since_last_cat"]).fillna(10 ** 6).to_numpy(float)
    share = ids.map(comp.set_index("account_id")["affinity"]).fillna(0.0).to_numpy(float)
    together = ids.map(rate.set_index("account_id")["together_rate"]).fillna(0.0).to_numpy(float)
    for reason, bad in ((NO_ANCHOR, since > float(cfg["anchor_days"])),
                        (NO_COMPLEMENT, share <= 0.0),
                        (ALREADY_TOGETHER, together > float(cfg["max_together_rate"]))):
        hit = elig["eligible"].to_numpy(bool) & bad
        elig.loc[hit, "eligible"] = False
        elig.loc[hit, "ineligible_reason"] = reason
    return elig


def score_frame(anchor: pd.DataFrame, comp: pd.DataFrame, rate: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    df = comp[["account_id", "interval_shrunk", "affinity"]].rename(columns={"affinity": "comp_share"})
    df = df.merge(anchor[["account_id", "affinity"]].rename(columns={"affinity": "anchor_share"}),
                  on="account_id", how="outer")
    df = df.merge(rate[["account_id", "together_rate"]], on="account_id", how="left")
    cap = float(cfg["max_together_rate"]) or 1.0
    room = np.clip(1.0 - df["together_rate"].fillna(0.0) / cap, 0.0, 1.0)
    df["affinity"] = np.sqrt(df["anchor_share"].fillna(0.0) * df["comp_share"].fillna(0.0)) * room
    df["overdue_ratio"] = float(cfg["full_gain_ratio"])
    return df[["account_id", "affinity", "overdue_ratio", "interval_shrunk"]]
