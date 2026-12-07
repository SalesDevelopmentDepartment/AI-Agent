from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.learning.bandit import thompson_shares

Z95 = 1.96


def arm(d) -> str:
    return f"diskon_{int(float(d))}"


def pooled(history: list[dict]) -> pd.DataFrame:
    rows = []
    for h in history:
        lo, hi = h.get("ci") or [None, None]
        if h.get("est") is None or lo is None or hi is None or not hi > lo:
            continue
        rows.append({"program": arm(h["discount_pct"]), "est": float(h["est"]), "se": (float(hi) - float(lo)) / (2 * Z95)})
    if not rows:
        return pd.DataFrame(columns=["program", "value", "se", "n"])
    df = pd.DataFrame(rows).assign(w=lambda x: 1.0 / x["se"] ** 2)
    g = df.groupby("program")
    return pd.DataFrame({"value": g.apply(lambda x: float((x["est"] * x["w"]).sum() / x["w"].sum()), include_groups=False),
                         "se": g["w"].sum() ** -0.5, "n": g.size()}).reset_index()


def shares(history: list[dict], discounts: list, floor: float) -> dict:
    est = pooled(history)
    return thompson_shares(est, {arm(d): 0.0 for d in discounts}, floor=float(floor))


def assign(ids, sh: dict, secret: bytes, exp_id: str) -> np.ndarray:
    u = hmac_uniform(pd.Series(ids).astype(str).to_numpy(), secret, f"{exp_id}|discount_arm")
    names = sorted(sh, key=lambda k: int(k.split("_")[1]))
    edges = np.cumsum([sh[n] for n in names])
    idx = np.minimum(np.searchsorted(edges / edges[-1], u, side="right"), len(names) - 1)
    return np.array([int(names[i].split("_")[1]) for i in idx])
