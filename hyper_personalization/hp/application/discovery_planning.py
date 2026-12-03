from __future__ import annotations

import pandas as pd

from hp.application import planning_service
from hp.domain.planning.rules import top_categories

DEFAULTS = {"assumed_max_conversion": 1.0}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("discovery") or {})}


def plan_cycle(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
               excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    as_of = pd.Timestamp(as_of)
    excluded = excluded or {}
    if gate_failures:
        return {"status": "NO_GO", "reasons": gate_failures, "candidates": []}
    crit = planning_service.critical_value(base_cfg)
    factor = float(rules(gov)["assumed_max_conversion"])
    rows, plans = [], {}
    for c in top_categories(lines, as_of, gov.get("max_candidate_categories")):
        info, plan = planning_service.evaluate(ds, lines, base_cfg, gov, as_of, secret, c, excluded.get(c, []), crit,
                                               {"upper_factor": factor})
        rows.append(info)
        if plan is not None:
            plans[c] = plan

    def describe(c, p):
        return (f"Discovery kategori '{c}' untuk member yang belum pernah membelinya tetapi pola belanjanya mirip "
                f"pembeli kategori ini: rasio detektabilitas {p['ratio']:.2f} tertinggi; diskon "
                f"{p['cfg']['offer']['discount_pct']}%; desain {p['design_row']['design']}.")

    return planning_service.choose(plans, rows, gov, as_of,
                                   "Tidak ada kategori discovery yang layak diuji dengan data & batas saat ini", describe)
