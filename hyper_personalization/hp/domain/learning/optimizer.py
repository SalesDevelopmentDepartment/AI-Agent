from __future__ import annotations

import numpy as np
import pandas as pd


def discount_plan(options: pd.DataFrame, budget: float, steps: int = 1000) -> pd.DataFrame:
    cols = ["segment", "discount_pct", "members", "value", "cost"]
    segs = sorted(options["segment"].astype(str).unique())
    if not segs:
        return pd.DataFrame(columns=cols)
    unit = max(float(budget), 1.0) / steps
    groups = [options[options["segment"].astype(str) == s].reset_index(drop=True) for s in segs]
    dp = np.zeros((len(segs) + 1, steps + 1))
    pick = np.full((len(segs) + 1, steps + 1), -1)
    for i, g in enumerate(groups, start=1):
        dp[i] = dp[i - 1]
        for j, o in g.iterrows():
            c = int(np.ceil(o["cost"] / unit - 1e-9))
            if o["value"] <= 0 or c > steps:
                continue
            cand = np.full(steps + 1, -np.inf)
            cand[c:] = dp[i - 1][:steps + 1 - c] + o["value"]
            better = cand > dp[i]
            dp[i][better], pick[i][better] = cand[better], j
    rows, b = [], steps
    for i in range(len(segs), 0, -1):
        j = pick[i][b]
        if j >= 0:
            o = groups[i - 1].iloc[j]
            rows.append({"segment": segs[i - 1], "discount_pct": o["discount_pct"], "members": int(o["members"]),
                         "value": float(o["value"]), "cost": float(o["cost"])})
            b -= int(np.ceil(o["cost"] / unit - 1e-9))
    return pd.DataFrame(rows[::-1], columns=cols)


def options_from_table(table: pd.DataFrame, sizes: pd.Series, face: dict) -> pd.DataFrame:
    rows = []
    for r in table.itertuples():
        n = int(sizes.get(r.segment, 0))
        if n <= 0:
            continue
        rows.append({"segment": str(r.segment), "discount_pct": r.discount_pct, "members": n,
                     "value": float(r.value) * n, "cost": float(face.get(r.discount_pct, 0.0)) * n})
    return pd.DataFrame(rows, columns=["segment", "discount_pct", "members", "value", "cost"])


def greedy(options: pd.DataFrame, budget: float) -> float:
    o = options[options["value"] > 0].sort_values("value", ascending=False).drop_duplicates("segment")
    spent, total = 0.0, 0.0
    for r in o.itertuples():
        if spent + r.cost <= budget:
            spent, total = spent + r.cost, total + r.value
    return total
