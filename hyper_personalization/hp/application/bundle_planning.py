from __future__ import annotations

import pandas as pd

from hp.application import complement_planning, planning_service

DEFAULTS = {"max_pairs": 8, "min_support": 0.01, "min_lift": 1.2, "lookback_days": 365, "assumed_max_conversion": 1.0}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("bundle") or {})}


def plan_cycle(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
               excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    as_of = pd.Timestamp(as_of)
    excluded = excluded or {}
    if gate_failures:
        return {"status": "NO_GO", "reasons": gate_failures, "candidates": []}
    pairs = complement_planning.candidate_pairs(lines, as_of, gov, rules(gov))
    if pairs.empty:
        return {"status": "NO_GO", "reasons": ["Tidak ada pasangan kategori yang cukup sering dibeli bersama"],
                "candidates": []}
    crit = planning_service.critical_value(base_cfg)
    factor = float(rules(gov)["assumed_max_conversion"])
    rows, plans = [], {}
    for p in pairs.itertuples(index=False):
        extra = {"anchor": p.anchor, "pair_lift": float(p.lift), "pair_confidence": float(p.confidence),
                 "upper_factor": factor, "upper_new_trip": False, "offer": {"bundle_with": p.anchor},
                 "cfg": {"bundle": {"anchor": p.anchor}}}
        info, plan = planning_service.evaluate(ds, lines, base_cfg, gov, as_of, secret, p.complement,
                                               excluded.get(p.complement, []), crit, extra)
        rows.append(info)
        if plan is not None:
            plans[f"{p.anchor}+{p.complement}"] = {**plan, "anchor": p.anchor, "pair_lift": float(p.lift)}

    def describe(key, p):
        return (f"Bundle '{p['anchor']}' + '{p['category']}' dipilih: diskon {p['cfg']['offer']['discount_pct']}% untuk "
                f"'{p['category']}' bila dibeli bersama '{p['anchor']}' dalam satu transaksi; rasio detektabilitas "
                f"{p['ratio']:.2f} tertinggi; desain {p['design_row']['design']}.")

    return planning_service.choose(plans, rows, gov, as_of,
                                   "Tidak ada bundle yang layak diuji dengan data & batas saat ini", describe)
