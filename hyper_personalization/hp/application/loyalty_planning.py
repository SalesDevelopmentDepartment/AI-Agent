from __future__ import annotations

import pandas as pd

from hp.application import planning_service
from hp.domain.planning.rules import top_categories

DEFAULTS = {"point_pct": [3, 5], "redemption_share": 0.7, "assumed_max_conversion": 1.0}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("loyalty") or {})}


def plan_cycle(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
               excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    as_of = pd.Timestamp(as_of)
    excluded = excluded or {}
    if gate_failures:
        return {"status": "NO_GO", "reasons": gate_failures, "candidates": []}
    r = rules(gov)
    crit = planning_service.critical_value(base_cfg)
    extra = {"discounts": list(r["point_pct"]), "upper_factor": float(r["assumed_max_conversion"]),
             "upper_discount_scale": float(r["redemption_share"]), "offer": {"benefit": "points"}}
    rows, plans = [], {}
    for c in top_categories(lines, as_of, gov.get("max_candidate_categories")):
        info, plan = planning_service.evaluate(ds, lines, base_cfg, gov, as_of, secret, c, excluded.get(c, []), crit,
                                               extra)
        rows.append(info)
        if plan is not None:
            plans[c] = plan

    def describe(c, p):
        return (f"Poin {p['cfg']['offer']['discount_pct']}% dari belanja '{c}' untuk pembeli rutin yang mendekati jadwal "
                f"belinya, sebagai pengganti diskon: rasio detektabilitas {p['ratio']:.2f} tertinggi; desain "
                f"{p['design_row']['design']}.")

    return planning_service.choose(plans, rows, gov, as_of,
                                   "Tidak ada kategori poin loyalty yang layak diuji dengan data & batas saat ini", describe)
