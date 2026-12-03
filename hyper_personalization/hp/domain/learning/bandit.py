from __future__ import annotations

import numpy as np
import pandas as pd


def thompson_shares(est: pd.DataFrame, prior: dict, draws: int = 20000, floor: float = 0.05, seed: int = 7,
                    prior_se: float | None = None) -> dict:
    progs = sorted(prior)
    rng = np.random.default_rng(seed)
    e = est.set_index("program") if len(est) else pd.DataFrame(columns=["value", "se"])
    scale = prior_se or (float(e["se"].median()) * 3 if len(e) and e["se"].notna().any() else 1.0)
    samples = []
    for p in progs:
        if p in e.index and np.isfinite(e.loc[p, "se"]) and e.loc[p, "se"] > 0:
            v, s = float(e.loc[p, "value"]), float(e.loc[p, "se"])
            prec = 1 / s ** 2 + 1 / scale ** 2
            mu, sd = (v / s ** 2) / prec, np.sqrt(1 / prec)
        else:
            mu, sd = 0.0, scale
        samples.append(rng.normal(mu, sd, draws))
    win = np.bincount(np.argmax(np.vstack(samples), axis=0), minlength=len(progs)) / draws
    floor = min(floor, 1.0 / len(progs))
    shares = floor + (1 - floor * len(progs)) * win
    return {p: round(float(v), 6) for p, v in zip(progs, shares)}


def blend(prior: dict, learned: dict, max_step: float = 0.25) -> dict:
    out = {p: prior.get(p, 0.0) + max(-max_step, min(max_step, learned.get(p, 0.0) - prior.get(p, 0.0))) for p in prior}
    total = sum(max(v, 0.0) for v in out.values())
    return {p: round(max(v, 0.0) / total, 6) for p, v in out.items()} if total > 0 else dict(prior)
