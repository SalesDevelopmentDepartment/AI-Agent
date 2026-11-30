from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.experiment.randomization import hmac_uniform

LOCKED = "contact_locked"
CAPPED = "contact_cap"
OTHER_SLOT = "contact_other_slot"


def slot_of(ids, secret: bytes, n_slots: int) -> np.ndarray:
    ids = np.asarray(list(map(str, ids)))
    if n_slots <= 1 or len(ids) == 0:
        return np.zeros(len(ids), dtype=int)
    return np.minimum((hmac_uniform(ids, secret, "contact|slot") * n_slots).astype(int), n_slots - 1)


def free_slot(used: list[int], n_slots: int) -> int | None:
    return next((s for s in range(max(1, n_slots)) if s not in set(used)), None)


def offer_counts(offers: pd.DataFrame, as_of, window_days: int) -> pd.Series:
    as_of = pd.Timestamp(as_of)
    if offers.empty:
        return pd.Series(dtype=int)
    start = pd.to_datetime(offers["start"])
    recent = offers[(start > as_of - pd.Timedelta(days=window_days)) & (start <= as_of)]
    return recent.groupby("account_id").size()


def active_locks(locks: pd.DataFrame, as_of) -> pd.DataFrame:
    if locks.empty:
        return locks
    as_of = pd.Timestamp(as_of)
    return locks[(pd.to_datetime(locks["start"]) <= as_of) & (pd.to_datetime(locks["end"]) > as_of)]


def blocked(locks: pd.DataFrame, offers: pd.DataFrame, as_of, max_offers: int, window_days: int,
            one_action: bool = True) -> pd.Series:
    out = {}
    counts = offer_counts(offers, as_of, window_days)
    for a in counts[counts >= max_offers].index:
        out[str(a)] = CAPPED
    if one_action:
        for a in active_locks(locks, as_of)["account_id"].astype(str).unique() if len(locks) else []:
            out.setdefault(a, LOCKED)
    return pd.Series(out, dtype=object)


def cap_breaches(offers: pd.DataFrame, max_offers: int, window_days: int) -> int:
    if offers.empty:
        return 0
    days = pd.to_datetime(offers["start"]).drop_duplicates().sort_values()
    worst = 0
    for d in days:
        c = offer_counts(offers, d, window_days)
        worst = max(worst, int((c > max_offers).sum()))
    return worst
