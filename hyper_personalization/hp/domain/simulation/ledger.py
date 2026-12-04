from __future__ import annotations

import pandas as pd

from hp.domain.simulation.truth import realized

COUNTS = ("delivered", "viewed", "redeemed", "incremental", "subsidized", "opted_out", "complaint")
MONEY = ("discount_rp", "points_cost_rp", "channel_cost_rp", "supplier_funding_rp", "inc_sales_rp",
         "inc_contribution_rp", "true_net_rp")


def metrics(t: pd.DataFrame) -> dict:
    if t is None or t.empty:
        return {"vouchers": 0, "members": 0, **{c: 0 for c in COUNTS}, **{m: 0.0 for m in MONEY}, "cost_rp": 0.0,
                "return_per_cost": None}
    out = {"vouchers": int(len(t)), "members": int(t["account_id"].nunique())}
    out |= {c: int(t[c].astype(bool).sum()) for c in COUNTS}
    out |= {m: float(t[m].sum()) for m in MONEY}
    cost = out["discount_rp"] + out["points_cost_rp"] + out["channel_cost_rp"] - out["supplier_funding_rp"]
    out["cost_rp"] = cost
    out["return_per_cost"] = (out["true_net_rp"] + cost) / cost if cost > 0 else None
    return out


def snapshot(truth: pd.DataFrame, as_of) -> dict:
    t = realized(truth, as_of)
    by = {str(code): metrics(g) for code, g in t.groupby("code", sort=True)} if len(t) else {}
    return {"date": str(pd.Timestamp(as_of).date()), "total": metrics(t), "programs": by}


def series(truth: pd.DataFrame, dates) -> list[dict]:
    return [snapshot(truth, d) for d in dates]
