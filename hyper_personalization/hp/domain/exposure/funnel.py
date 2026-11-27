from __future__ import annotations

import math

import pandas as pd

ONE_SIDED_Z95 = 1.6449
STEPS = ("assigned", "delivered", "viewed", "redeemed")


def funnel(recipients: pd.DataFrame, delivered: set | None, viewed: set | None, redeemed: set | None) -> pd.DataFrame:
    r = recipients.copy()
    r["assigned"] = True
    for step, ids, col in (("delivered", delivered, "voucher_id"), ("viewed", viewed, "voucher_id"),
                           ("redeemed", redeemed, "account_id")):
        r[step] = r[col].astype(str).isin(ids) if ids is not None else pd.NA
    rows = []
    for name, g in [("total", r)] + [(f"cohort {c}", g) for c, g in r.groupby("cohort")]:
        row = {"group": name, "assigned": int(len(g))}
        for step in STEPS[1:]:
            if g[step].isna().all():
                row[step], row[f"{step}_rate"] = None, None
            else:
                n = int(g[step].fillna(False).astype(bool).sum())
                row[step], row[f"{step}_rate"] = n, n / len(g) if len(g) else None
        rows.append(row)
    return pd.DataFrame(rows)


def failure_flag(n_failed: int, n_known: int, threshold: float, min_known: int) -> dict:
    if n_known < max(min_known, 1):
        return {"rate": None, "lower95": None, "flagged": False}
    p = n_failed / n_known
    lower = p - ONE_SIDED_Z95 * math.sqrt(p * (1 - p) / n_known)
    return {"rate": p, "lower95": lower, "flagged": bool(p > threshold and lower > threshold)}
