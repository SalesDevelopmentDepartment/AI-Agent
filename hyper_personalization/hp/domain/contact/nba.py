from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.experiment.randomization import hmac_uniform

OTHER_ACTION = "nba_other_action"
DEFAULTS = {"enabled": True, "period_days": 91,
            "weights": {"promotion": 0.4, "complement": 0.2, "discovery": 0.2, "bundle": 0.2}}


def rules(gov: dict) -> dict:
    r = {**DEFAULTS, **(gov.get("nba") or {})}
    r["weights"] = {k: float(v) for k, v in r["weights"].items() if float(v) > 0}
    return r


def period(as_of, days: int) -> int:
    return int((pd.Timestamp(as_of).normalize() - pd.Timestamp("2020-01-01")).days // int(days))


def shares(weights: dict, programs) -> dict:
    w = {p: weights[p] for p in programs if p in weights}
    total = sum(w.values())
    return {p: v / total for p, v in w.items()} if total > 0 else {}


def allocate(ids, secret: bytes, as_of, r: dict, programs) -> pd.DataFrame:
    s = shares(r["weights"], programs)
    ids = pd.Series(list(map(str, ids)), dtype=object)
    if not s:
        return pd.DataFrame({"account_id": ids, "program": None, "propensity": np.nan})
    names = sorted(s)
    edges = np.cumsum([s[n] for n in names])
    u = hmac_uniform(ids.to_numpy(), secret, f"nba|{period(as_of, r['period_days'])}")
    idx = np.minimum(np.searchsorted(edges, u, side="right"), len(names) - 1)
    chosen = np.array(names, dtype=object)[idx]
    return pd.DataFrame({"account_id": ids, "program": chosen, "propensity": [s[c] for c in chosen]})


def apply(elig: pd.DataFrame, own: str, secret: bytes, as_of, r: dict, programs) -> pd.DataFrame:
    if own not in shares(r["weights"], programs) or len(shares(r["weights"], programs)) < 2:
        return elig
    a = allocate(elig["account_id"], secret, as_of, r, programs)
    hit = elig["eligible"].to_numpy(bool) & (a["program"].to_numpy(object) != own)
    out = elig.copy()
    out.loc[hit, "eligible"] = False
    out.loc[hit, "ineligible_reason"] = OTHER_ACTION
    return out
