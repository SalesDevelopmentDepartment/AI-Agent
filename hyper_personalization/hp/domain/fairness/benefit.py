from __future__ import annotations

import math

import numpy as np
import pandas as pd

from hp.domain.experiment.estimation import stratum_effect

Z95 = 1.96


def _chi2_sf(q: float, df: int) -> float:
    if df <= 0 or not math.isfinite(q):
        return float("nan")
    x, k = q / 2.0, df / 2.0
    term = total = 1.0 / math.gamma(k + 1)
    for i in range(1, 500):
        term *= x / (k + i)
        total += term
        if term < 1e-14 * total:
            break
    return float(max(0.0, 1.0 - math.exp(k * math.log(x) - x) * total)) if x > 0 else 1.0


def group_effects(df: pd.DataFrame, group_col: str) -> pd.DataFrame:
    rows = []
    for g, d in df[df["s_flag"] == 1].groupby(group_col, dropna=False):
        z = d["z_offer"].to_numpy(int)
        e = stratum_effect(d["y"].to_numpy(float), d["x"].to_numpy(float), z)
        k = float(d.loc[d["z_offer"] == 1, "k"].mean()) if (z == 1).any() else 0.0
        net = e["est"] - k
        rows.append({"group": "tidak diketahui" if pd.isna(g) else str(g), "n_accounts": int(len(d)),
                     "n_treated": e["n_t"], "n_control": e["n_c"], "effect_net": net, "se": e["se"],
                     "ci_low": net - Z95 * e["se"], "ci_high": net + Z95 * e["se"]})
    return pd.DataFrame(rows)


def heterogeneity(t: pd.DataFrame) -> dict:
    v = t[np.isfinite(t["se"]) & (t["se"] > 0)]
    if len(v) < 2:
        return {"q": float("nan"), "df": 0, "p_value": float("nan")}
    w = 1.0 / v["se"] ** 2
    pooled = float((w * v["effect_net"]).sum() / w.sum())
    q = float((w * (v["effect_net"] - pooled) ** 2).sum())
    return {"q": q, "df": int(len(v) - 1), "p_value": _chi2_sf(q, len(v) - 1)}


def flag_harm(t: pd.DataFrame, min_group_size: int) -> pd.DataFrame:
    t = t.copy()
    t["flagged"] = (t["n_accounts"] >= min_group_size) & (t["ci_high"] < 0)
    return t
