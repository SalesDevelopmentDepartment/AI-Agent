from __future__ import annotations

import pandas as pd

from hp.application import planning_service


def active_promos(promos: list[dict], as_of) -> list[dict]:
    as_of = pd.Timestamp(as_of)
    return [p for p in promos if pd.Timestamp(p["valid_from"]) <= as_of <= pd.Timestamp(p["valid_to"])]


def plan_cycle(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
               excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    as_of = pd.Timestamp(as_of)
    excluded = excluded or {}
    if gate_failures:
        return {"status": "NO_GO", "reasons": gate_failures, "candidates": []}
    promos = active_promos((base_cfg.get("supplier") or {}).get("promos") or [], as_of)
    if not promos:
        return {"status": "NO_GO", "reasons": ["Belum ada promo supplier aktif dengan data pendanaan per kategori"],
                "candidates": []}
    crit = planning_service.critical_value(base_cfg)
    rows, plans = [], {}
    for p in promos:
        own = 1.0 - float(p["funded_share"])
        extra = {"supplier": p["supplier"], "promo_id": p["promo_id"], "funded_share": float(p["funded_share"]),
                 "discounts": [p["discount_pct"]], "margin_discount_scale": own, "upper_discount_scale": own,
                 "offer": {"funding_source": "supplier", "supplier": p["supplier"], "funded_share": float(p["funded_share"]),
                           "supplier_promo_id": p["promo_id"]}}
        info, plan = planning_service.evaluate(ds, lines, base_cfg, gov, as_of, secret, p["category"],
                                               excluded.get(p["category"], []), crit, extra)
        rows.append(info)
        if plan is not None:
            plans[p["promo_id"]] = {**plan, "supplier": p["supplier"], "funded_share": float(p["funded_share"])}

    def describe(key, p):
        return (f"Promo supplier '{key}' ({p['supplier']}, {p['funded_share']:.0%} didanai supplier) untuk "
                f"'{p['category']}' lolos gate relevansi yang sama dengan offer internal: rasio detektabilitas "
                f"{p['ratio']:.2f} tertinggi; desain {p['design_row']['design']}.")

    return planning_service.choose(plans, rows, gov, as_of,
                                   "Tidak ada promo supplier yang lolos gate relevansi dan ekonomi", describe)
