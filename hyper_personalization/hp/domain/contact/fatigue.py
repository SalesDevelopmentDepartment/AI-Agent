from __future__ import annotations

import numpy as np
import pandas as pd

BUCKETS = [(0, 0, "0"), (1, 1, "1"), (2, 2, "2"), (3, 4, "3-4"), (5, 10 ** 6, "5+")]


def opted_out(accounts: pd.DataFrame) -> pd.Series:
    out = pd.Series(False, index=accounts.index)
    for c in ("marketing_consent", "push_opt_in"):
        if c in accounts:
            out |= ~accounts[c].fillna(False).astype(bool)
    return out


def optout_by_frequency(accounts: pd.DataFrame, contacts: pd.Series) -> dict:
    ids = accounts["account_id"].astype(str)
    n = ids.map(contacts).fillna(0).astype(int).to_numpy()
    y = opted_out(accounts).to_numpy(bool)
    rows = []
    for lo, hi, label in BUCKETS:
        m = (n >= lo) & (n <= hi)
        if m.sum() == 0:
            continue
        rows.append({"contacts": label, "members": int(m.sum()), "optout_rate": float(y[m].mean())})
    slope, se = _slope(n.astype(float), y.astype(float))
    return {"buckets": rows, "slope_per_contact": slope, "se": se, "members": int(len(ids)),
            "contacted": int((n > 0).sum())}


def _slope(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    if len(x) < 3 or np.var(x) == 0:
        return float("nan"), float("nan")
    xc = x - x.mean()
    b = float((xc * (y - y.mean())).sum() / (xc ** 2).sum())
    resid = y - y.mean() - b * xc
    se = float(np.sqrt((resid ** 2).sum() / (len(x) - 2) / (xc ** 2).sum()))
    return b, se
