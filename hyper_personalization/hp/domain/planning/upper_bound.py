from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.simulation import sku_members
from hp.domain.simulation.members import baseline

STATUS = "batas atas efek di bawah MDE"


def per_member(prof: pd.DataFrame, discount_pct: float, max_units: float, cap_rp: float | None,
               new_trip: bool = True) -> pd.Series:
    disc = discount_pct / 100.0 * np.minimum(prof["ticket"], max_units * prof["unit_price"])
    if cap_rp:
        disc = np.minimum(disc, float(cap_rp))
    basket = prof["ticket"] * prof["margin"]
    trip = np.maximum(prof["trip_net"] * prof["trip_margin"], basket) if new_trip else basket
    return (1.0 - prof["p0"]) * (trip - disc)


def effect(lines: pd.DataFrame, target_ids, category: str, as_of, valid_days: int, discount_pct: float,
           max_units: float, cap_rp: float | None = None, new_trip: bool = True) -> float:
    ids = pd.Index(pd.Series(list(target_ids), dtype=str).unique())
    if not len(ids):
        return 0.0
    prof = baseline(lines, ids, category, as_of, valid_days)
    return float(per_member(prof, discount_pct, max_units, cap_rp, new_trip).mean())


def gate(lift_effect: float, upper: float, enabled: bool) -> tuple[float, bool]:
    if not enabled:
        return lift_effect, False
    return min(lift_effect, upper), upper < lift_effect


def effect_sku(lines: pd.DataFrame, targets: pd.DataFrame, as_of, valid_days: int, discount_pct: float,
               max_units: float, new_trip: bool = True) -> float:
    t = targets.assign(account_id=targets["account_id"].astype(str)).drop_duplicates("account_id")
    if t.empty:
        return 0.0
    ids = pd.Index(t["account_id"])
    prof = sku_members.baseline(lines, ids, t.set_index("account_id")["sku"].astype(str), as_of, valid_days)
    return float(per_member(prof, discount_pct, max_units, None, new_trip).mean())
