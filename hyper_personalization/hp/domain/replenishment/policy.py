from __future__ import annotations

import pandas as pd

PROGRAM = "replenishment"
NOT_REGULAR = "not_regular_buyer"


LOYALTY = "loyalty"


def is_replenishment(cfg: dict) -> bool:
    return cfg.get("program") == PROGRAM


def needs_regular_buyers(cfg: dict) -> bool:
    return cfg.get("program") in (PROGRAM, LOYALTY)


def regular_buyers(elig: pd.DataFrame, catf: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    days = elig["account_id"].map(catf.set_index("account_id")["n_cat_purchase_days"]).fillna(0).to_numpy(float)
    hit = elig["eligible"].to_numpy(bool) & (days < float(cfg["min_purchase_days"]))
    out = elig.copy()
    out.loc[hit, "eligible"] = False
    out.loc[hit, "ineligible_reason"] = NOT_REGULAR
    return out
