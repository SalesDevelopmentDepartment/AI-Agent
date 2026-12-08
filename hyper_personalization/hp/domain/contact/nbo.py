from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.contact.nba import NONE

DEFAULTS = {"enabled": True, "explore_share": 0.2, "min_programs": 2, "min_arm": 30, "z": 1.96,
            "allow_no_action": True}


def policy(table: pd.DataFrame, programs, explore: float, allow_none: bool = True) -> dict:
    progs = sorted(set(programs))
    out = {}
    for s, g in table.groupby("segment"):
        g = g[g["program"].isin(progs)]
        if g.empty:
            continue
        best = g.loc[g["value"].idxmax()]
        w = {p: float(explore) / len(progs) for p in progs}
        if best["value"] > 0:
            w[best["program"]] += 1.0 - float(explore)
        elif allow_none:
            w[NONE] = 1.0 - float(explore)
        else:
            w = {p: 1.0 / len(progs) for p in progs}
        out[str(s)] = {p: round(v, 6) for p, v in w.items()}
    return out


def value(table: pd.DataFrame, weights: dict, logged: dict, sizes: pd.Series, z: float = 1.96) -> dict:
    segs = [s for s in weights if s in sizes.index and sizes[s] > 0]
    if not segs:
        return {"available": False}
    n = float(sizes[segs].sum())
    vp = vl = var = 0.0
    for s in segs:
        f = float(sizes[s]) / n
        g = table[table["segment"] == s].set_index("program")
        for p, row in g.iterrows():
            a, b = float(weights[s].get(p, 0.0)), float(logged.get(p, 0.0))
            vp += f * a * float(row["value"])
            vl += f * b * float(row["value"])
            var += (f * (a - b)) ** 2 * float(row["se"]) ** 2
    se = float(np.sqrt(var))
    diff = vp - vl
    return {"available": True, "value_policy": vp, "value_logged": vl, "diff": diff, "se": se,
            "lower": diff - float(z) * se, "members": int(n), "segments": len(segs)}


def evidence(table: pd.DataFrame) -> list[str]:
    return sorted(table["program"].unique()) if len(table) else []
