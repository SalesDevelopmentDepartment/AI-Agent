from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.targeting import policy

ALL_CATEGORY = "semua_kategori"
PROGRAM = "winback"
STILL_ACTIVE = "still_active"


def is_all(category) -> bool:
    return category == ALL_CATEGORY


def is_winback(cfg: dict) -> bool:
    return cfg.get("program") == PROGRAM


def category_lines(lines: pd.DataFrame, category: str) -> pd.DataFrame:
    return lines if is_all(category) else lines[lines["category"] == category]


def eligibility(accounts: pd.DataFrame, acct_feats: pd.DataFrame, store_sku: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    rules = {**cfg, "active_recency_days": cfg["max_lapse_days"]}
    elig = policy.eligibility(accounts, acct_feats, store_sku, store_sku["sku"].unique().tolist(), rules)
    rec = accounts[["account_id"]].merge(acct_feats[["account_id", "recency_days"]], on="account_id", how="left")
    recent = elig["eligible"].to_numpy() & (rec["recency_days"].fillna(10 ** 6).to_numpy() < cfg["min_lapse_days"])
    elig.loc[recent, "eligible"] = False
    elig.loc[recent, "ineligible_reason"] = STILL_ACTIVE
    return elig


def value_weight(acct_feats: pd.DataFrame, quantile: float = 0.95) -> pd.DataFrame:
    v = acct_feats["contribution_365"].clip(lower=0.0)
    top = float(v.quantile(quantile)) if len(v) else 0.0
    w = (v / top).clip(0.0, 1.0) if top > 0 else pd.Series(0.0, index=v.index)
    return pd.DataFrame({"account_id": acct_feats["account_id"], "value_weight": w.to_numpy()})


def lapse_frame(visit_feats: pd.DataFrame, acct_feats: pd.DataFrame) -> pd.DataFrame:
    df = visit_feats.merge(value_weight(acct_feats), on="account_id", how="left")
    df["affinity"] = df["value_weight"].fillna(0.0)
    return df.drop(columns=["value_weight"])


def basket_face_value(avg_basket: pd.Series, discount_pct: float, cap_rp: float | None) -> float:
    b = avg_basket.replace([np.inf, -np.inf], np.nan).dropna()
    face = discount_pct / 100 * float(b.median()) if len(b) else 0.0
    return min(face, float(cap_rp)) if cap_rp else face
