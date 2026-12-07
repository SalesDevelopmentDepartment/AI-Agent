from __future__ import annotations

import pandas as pd

from hp.application import planning_service, sku_promotion_planning
from hp.domain.complement.association import category_pairs
from hp.domain.planning.rules import top_categories
from hp.domain.targeting import new_product

DEFAULTS = {"max_pairs": 8, "min_support": 0.01, "min_lift": 1.2, "lookback_days": 365, "assumed_max_conversion": 1.0}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("complement") or {})}


def candidate_pairs(lines: pd.DataFrame, as_of, gov: dict, r: dict | None = None) -> pd.DataFrame:
    r = r or rules(gov)
    cats = top_categories(lines, as_of, gov.get("max_candidate_categories"))
    pairs = category_pairs(lines, as_of, cats, int(r["lookback_days"]), float(r["min_support"]), float(r["min_lift"]))
    return pairs.drop_duplicates("complement").head(int(r["max_pairs"])).reset_index(drop=True)


def plan_new_product(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
                     excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    out = sku_promotion_planning.search(
        ds, lines, base_cfg, gov, as_of, secret, excluded, gate_failures, new_product.CATEGORY,
        float(rules(gov)["assumed_max_conversion"]),
        "Tidak ada tingkat diskon produk baru yang layak diuji dengan data & batas saat ini",
        "Produk baru sedang berjalan di produksi atau sudah dihentikan")
    if out["status"] != "GO":
        return out
    out["rationale"] = (f"Produk baru: setiap member mendapat voucher 1 SKU dari kategori yang belum pernah ia beli, "
                        f"utamanya pelengkap dari belanja rutinnya, cadangannya kategori yang disukai pembeli serupa; "
                        f"diskon {out['cfg']['offer']['discount_pct']}% (terkecil yang lolos uji detektabilitas, "
                        f"rasio {out.pop('ratio'):.2f}); desain {out['design_row']['design']}.")
    return out


def plan_cycle(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
               excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    if (base_cfg.get("offer") or {}).get("unit") == new_product.UNIT:
        return plan_new_product(ds, lines, base_cfg, gov, as_of, secret, excluded, gate_failures)
    as_of = pd.Timestamp(as_of)
    excluded = excluded or {}
    if gate_failures:
        return {"status": "NO_GO", "reasons": gate_failures, "candidates": []}
    pairs = candidate_pairs(lines, as_of, gov)
    if pairs.empty:
        return {"status": "NO_GO", "reasons": ["Tidak ada pasangan kategori yang cukup sering dibeli bersama"],
                "candidates": []}
    crit = planning_service.critical_value(base_cfg)
    factor = float(rules(gov)["assumed_max_conversion"])
    rows, plans = [], {}
    for p in pairs.itertuples(index=False):
        extra = {"anchor": p.anchor, "pair_lift": float(p.lift), "pair_confidence": float(p.confidence),
                 "pair_support": float(p.support), "upper_factor": factor, "cfg": {"complement": {"anchor": p.anchor}}}
        info, plan = planning_service.evaluate(ds, lines, base_cfg, gov, as_of, secret, p.complement,
                                               excluded.get(p.complement, []), crit, extra)
        rows.append(info)
        if plan is not None:
            plans[f"{p.anchor}>{p.complement}"] = {**plan, "anchor": p.anchor, "pair_lift": float(p.lift)}

    def describe(key, p):
        return (f"Pelengkap '{p['category']}' untuk pembeli '{p['anchor']}' dipilih: dibeli bersama {p['pair_lift']:.1f}x "
                f"lebih sering dari kebetulan, rasio detektabilitas {p['ratio']:.2f} tertinggi; diskon "
                f"{p['cfg']['offer']['discount_pct']}%; desain {p['design_row']['design']}.")

    return planning_service.choose(plans, rows, gov, as_of,
                                   "Tidak ada pasangan pelengkap yang layak diuji dengan data & batas saat ini", describe)
