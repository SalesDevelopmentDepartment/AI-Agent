from __future__ import annotations

import pandas as pd

CATEGORY = "poin_sku_favorit"
PROGRAM = "loyalty"
UNIT = "sku"
NOT_NEAR_DUE = "not_near_due"
NEEDS_DISCOUNT = "needs_discount_not_points"
STABLE = "stable_no_benefit_needed"
RULE_WINDOW = (0.7, 1.5)


def is_loyalty_sku(cfg: dict) -> bool:
    return cfg.get("program") == PROGRAM and (cfg.get("offer") or {}).get("unit") == UNIT


def rule_override(fav: pd.DataFrame) -> pd.Series:
    r = fav["overdue_ratio"].fillna(0.0)
    near = (r >= RULE_WINDOW[0]) & (r <= RULE_WINDOW[1])
    ids = fav["account_id"].astype(str).to_numpy()
    return pd.Series(near.map({True: "", False: NOT_NEAR_DUE}).to_numpy(object), index=ids)


def margin_rules(cfg: dict, redemption_share: float) -> dict:
    return {**cfg["eligibility"], "discount_pct": float(cfg["offer"]["discount_pct"] or 0) * float(redemption_share)}
