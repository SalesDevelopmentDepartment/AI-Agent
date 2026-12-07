from __future__ import annotations

import pandas as pd

from hp.application import planning_service, sku_promotion_planning
from hp.domain.planning.rules import top_categories
from hp.domain.targeting import loyalty_sku

DEFAULTS = {"point_pct": [3, 5], "redemption_share": 0.7, "assumed_max_conversion": 1.0}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("loyalty") or {})}


def plan_sku(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
             excluded: dict | None, gate_failures: list[str] | None) -> dict:
    r = rules(gov)
    cfg = {**base_cfg, "offer": {**base_cfg["offer"], "benefit": "points",
                                 "redemption_share": float(r["redemption_share"])}}
    g = {**gov, "allowed_discount_pct": list(r["point_pct"])}
    out = sku_promotion_planning.search(ds, lines, cfg, g, as_of, secret, excluded, gate_failures,
                                        loyalty_sku.CATEGORY, None,
                                        "Tidak ada tingkat poin SKU favorit yang layak diuji dengan data & batas saat ini",
                                        "Poin SKU favorit sedang berjalan di produksi atau sudah dihentikan")
    if out["status"] != "GO":
        return out
    out["face_value_max"] = out["face_value_max"] * float(r["redemption_share"])
    d = out["cfg"]["offer"]["discount_pct"]
    out["rationale"] = (f"Poin {d}% untuk SKU favorit member yang hampir pasti membeli tetapi mulai goyah, sebagai "
                        f"pengganti diskon (rasio detektabilitas {out.pop('ratio'):.2f}); biaya poin dihitung dari "
                        f"{float(r['redemption_share']):.0%} poin yang ditukar; desain {out['design_row']['design']}.")
    return out


def plan_cycle(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
               excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    if loyalty_sku.is_loyalty_sku(base_cfg):
        return plan_sku(ds, lines, base_cfg, gov, as_of, secret, excluded, gate_failures)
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
