from __future__ import annotations

import numpy as np
import pandas as pd

TO_WINBACK = "reserved_winback"
TO_PROMOTION = "reserved_promotion"
DEFAULTS = {"enabled": True, "lapse_ratio": 1.5, "min_lapse_days": 30, "overlap_max_recency_days": 60}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("arbitration") or {})}


def contested(recency: pd.Series, r: dict) -> np.ndarray:
    rec = recency.to_numpy(float)
    return (rec >= float(r["min_lapse_days"])) & (rec <= float(r["overlap_max_recency_days"]))


def apply(elig: pd.DataFrame, recency: pd.Series, visit_ratio: pd.Series, winback: bool, r: dict) -> pd.DataFrame:
    lapsing = np.nan_to_num(visit_ratio.to_numpy(float), nan=0.0) >= float(r["lapse_ratio"])
    hit = elig["eligible"].to_numpy(bool) & contested(recency, r) & (~lapsing if winback else lapsing)
    out = elig.copy()
    out.loc[hit, "eligible"] = False
    out.loc[hit, "ineligible_reason"] = TO_PROMOTION if winback else TO_WINBACK
    return out
