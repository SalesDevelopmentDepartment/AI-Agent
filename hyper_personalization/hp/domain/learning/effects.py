from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.experiment.estimation import stratum_effect

COLUMNS = ["program", "segment", "n_t", "n_c", "effect", "se", "cost", "value", "value_low"]


def net(df: pd.DataFrame) -> pd.Series:
    return df["y"].astype(float) - df["k"].fillna(0.0).astype(float)


def segment_table(df: pd.DataFrame, min_arm: int = 30, z: float = 1.0) -> pd.DataFrame:
    rows = []
    for (p, s), g in df.groupby(["program", "segment"]):
        if (g["z_offer"] == 1).sum() < min_arm or (g["z_offer"] == 0).sum() < min_arm:
            continue
        r = stratum_effect(g["y"], g["x"], g["z_offer"])
        cost = float(g.loc[g["z_offer"] == 1, "k"].fillna(0.0).mean())
        rows.append({"program": p, "segment": s, "n_t": r["n_t"], "n_c": r["n_c"], "effect": r["est"], "se": r["se"],
                     "cost": cost, "value": r["est"] - cost, "value_low": r["est"] - cost - z * r["se"]})
    return pd.DataFrame(rows, columns=COLUMNS)


def program_estimates(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for p, g in df.groupby("program"):
        r = stratum_effect(g["y"], g["x"], g["z_offer"])
        cost = float(g.loc[g["z_offer"] == 1, "k"].fillna(0.0).mean())
        rows.append({"program": p, "n": int(len(g)), "value": r["est"] - cost, "se": r["se"]})
    return pd.DataFrame(rows, columns=["program", "n", "value", "se"])


def best_by_segment(table: pd.DataFrame, programs, explore: float = 0.1, use_lower: bool = False) -> dict:
    col = "value_low" if use_lower else "value"
    progs = sorted(set(programs))
    out = {}
    for s, g in table.groupby("segment"):
        g = g[g["program"].isin(progs)]
        if g.empty:
            continue
        best = g.loc[g[col].idxmax()]
        w = {p: explore / len(progs) for p in progs}
        if best[col] > 0:
            w[best["program"]] += 1.0 - explore
        else:
            w = {p: 1.0 / len(progs) for p in progs}
        out[str(s)] = {p: round(v, 6) for p, v in w.items()}
    return out


def ips(df: pd.DataFrame, target: dict, default: dict) -> dict:
    d = df[df["propensity"].notna() & (df["propensity"] > 0)].copy()
    if d.empty:
        return {"available": False}
    r = net(d).to_numpy(float)
    pi = np.array([(target.get(str(s)) or default).get(p, 0.0) for s, p in zip(d["segment"], d["program"])])
    w = pi / d["propensity"].to_numpy(float)
    v_t = float(np.sum(w * r) / max(np.sum(w), 1e-12))
    n = len(r)
    se_t = float(np.sqrt(np.sum((w * (r - v_t)) ** 2)) / max(np.sum(w), 1e-12))
    return {"available": True, "n": n, "value_logged": float(r.mean()), "se_logged": float(r.std(ddof=1) / np.sqrt(n)),
            "value_target": v_t, "se_target": se_t, "effective_n": float(np.sum(w) ** 2 / max(np.sum(w ** 2), 1e-12))}
