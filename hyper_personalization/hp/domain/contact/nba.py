from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.experiment.randomization import hmac_uniform

OTHER_ACTION = "nba_other_action"
NO_ACTION = "nbo_no_action"
NONE = "tanpa_aksi"
QUEUE = "queue"
QUEUE_SPARE = "nba_queue_spare"
QUEUE_MARGIN = 1.2
QUEUE_MIN_SHARE = 0.95
QUEUE_MIN_ACCOUNTS = 50
QUEUE_STEP = 1.5
DEFAULTS = {"enabled": True, "period_days": 91,
            "weights": {"promotion": 0.4, "complement": 0.2, "discovery": 0.2, "bundle": 0.2}}


def rules(gov: dict) -> dict:
    r = {**DEFAULTS, **(gov.get("nba") or {})}
    r["weights"] = {k: float(v) for k, v in r["weights"].items() if float(v) > 0}
    return r


def period(as_of, days: int) -> int:
    return int((pd.Timestamp(as_of).normalize() - pd.Timestamp("2020-01-01")).days // int(days))


def shares(weights: dict, programs) -> dict:
    w = {p: weights[p] for p in [*programs, NONE] if p in weights}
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


def allocate_by_segment(ids, segments, secret: bytes, as_of, r: dict, programs, seg_weights: dict) -> pd.DataFrame:
    ids = pd.Series(list(map(str, ids)), dtype=object)
    segments = pd.Series(list(segments), index=ids.index).astype(str)
    out = allocate(ids, secret, as_of, r, programs)
    for seg, w in seg_weights.items():
        m = (segments == seg).to_numpy()
        s = shares(w, programs)
        if not m.any() or not s:
            continue
        sub = allocate(ids[m], secret, as_of, {**r, "weights": s}, programs)
        out.loc[m, ["program", "propensity"]] = sub[["program", "propensity"]].to_numpy()
    return out


def is_queue(r: dict | None) -> bool:
    return bool(r) and r.get("mode") == QUEUE


def queue_fraction(ratio: float, threshold: float, n: int, margin: float = QUEUE_MARGIN) -> float:
    if ratio <= 0 or n <= 0:
        return 1.0
    f = min(1.0, (float(threshold) * float(margin) / float(ratio)) ** 2)
    f = max(f, min(1.0, QUEUE_MIN_ACCOUNTS / n))
    return 1.0 if f >= QUEUE_MIN_SHARE else f


def spare(ids, secret: bytes, key: str, fraction: float) -> np.ndarray:
    ids = np.asarray(list(map(str, ids)), dtype=object)
    return hmac_uniform(ids, secret, f"queue|{key}") >= float(fraction)


def apply(elig: pd.DataFrame, own: str, secret: bytes, as_of, r: dict, programs,
          segments: pd.Series | None = None) -> pd.DataFrame:
    if is_queue(r):
        return elig
    if own not in shares(r["weights"], programs) or len(shares(r["weights"], programs)) < 2:
        return elig
    if r.get("segment_weights") and segments is not None:
        a = allocate_by_segment(elig["account_id"], segments, secret, as_of, r, programs, r["segment_weights"])
    else:
        a = allocate(elig["account_id"], secret, as_of, r, programs)
    hit = elig["eligible"].to_numpy(bool) & (a["program"].to_numpy(object) != own)
    out = elig.copy()
    out.loc[hit, "eligible"] = False
    out.loc[hit, "ineligible_reason"] = OTHER_ACTION
    out.loc[hit & (a["program"].to_numpy(object) == NONE), "ineligible_reason"] = NO_ACTION
    return out
