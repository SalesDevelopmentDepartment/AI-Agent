from __future__ import annotations

import copy

import pandas as pd

from hp.application import planning_service, sku_promotion_planning
from hp.domain.supplier import sku_promo

NO_PROMO = "Belum ada promo supplier aktif dengan data pendanaan per SKU"
NO_SKUS = "Promo supplier harus memuat daftar SKU atau kode supplier; promo level kategori tidak dipakai"
INTERNAL = "kode internal PEPITO PROJECT (produk sendiri), bukan supplier"


def active_promos(promos: list[dict], as_of) -> list[dict]:
    as_of = pd.Timestamp(as_of)
    return [p for p in promos if pd.Timestamp(p["valid_from"]) <= as_of <= pd.Timestamp(p["valid_to"])]


def promo_cfg(base_cfg: dict, promo: dict, share: float) -> dict:
    cfg = copy.deepcopy(base_cfg)
    cfg["supplier"] = {**(cfg.get("supplier") or {}), "promo": promo}
    cfg["offer"].update({"unit": sku_promo.UNIT, "funding_source": "supplier", "supplier": promo["supplier"],
                         "supplier_promo_id": str(promo["promo_id"]), "funded_share": round(share, 4)})
    return cfg


def _sku_row(key: str, promo: dict, t: pd.DataFrame, share: float) -> dict:
    bad = t[~t["ok"]].sort_values("funding_needed_rp", ascending=False)
    return {"category": key, "supplier": promo["supplier"], "promo_id": str(promo["promo_id"]),
            "discount_pct": float(promo["discount_pct"]), "funded_share": share, "n_skus": int(len(t)),
            "n_skus_margin_ok": int(t["ok"].sum()),
            "skus_below_floor": ", ".join(f"{s} (+Rp{v:,.0f}/unit)".replace(",", ".")
                                          for s, v in bad["funding_needed_rp"].head(5).items())}


def plan_cycle(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
               excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    as_of = pd.Timestamp(as_of)
    excluded = excluded or {}
    if gate_failures:
        return {"status": "NO_GO", "reasons": gate_failures, "candidates": []}
    promos = active_promos((base_cfg.get("supplier") or {}).get("promos") or [], as_of)
    if not promos:
        return {"status": "NO_GO", "reasons": [NO_PROMO], "candidates": []}
    usable = [p for p in promos if sku_promo.is_sku_promo(p)]
    if not usable:
        return {"status": "NO_GO", "reasons": [NO_SKUS], "candidates": []}
    crit = planning_service.critical_value(base_cfg)
    floor = float(gov["min_margin_after_discount"])
    rows, plans = [], {}
    for p in usable:
        key = str(p["promo_id"])
        if sku_promo.is_internal(p):
            rows.append({"category": key, "supplier": p["supplier"], "promo_id": key, "status": INTERNAL})
            continue
        t = sku_promo.terms(lines, as_of, p, ds["products"], floor)
        share = sku_promo.funded_share(t)
        row = _sku_row(key, p, t, share)
        if excluded.get(key) == "ALL":
            rows.append({**row, "status": "excluded (hasil siklus sebelumnya / produksi)"})
            continue
        if not t["ok"].any():
            rows.append({**row, "status": "tidak ada SKU yang lolos margin floor setelah dana supplier"})
            continue
        info, plan = sku_promotion_planning._candidate(ds, lines, promo_cfg(base_cfg, p, share), gov, as_of, secret,
                                                       float(p["discount_pct"]), crit, key)
        rows.append({**info, **row, "status": info["status"]})
        if plan is not None:
            plans[key] = {**plan, "category": key, "supplier": p["supplier"], "funded_share": share,
                          "n_skus_ok": row["n_skus_margin_ok"], "n_skus": row["n_skus"]}

    def describe(key, p):
        return (f"Promo supplier '{key}' ({p['supplier']}, dana supplier {p['funded_share']:.0%} dari diskon): "
                f"{p['n_skus_ok']} dari {p['n_skus']} SKU lolos margin floor setelah dana; tiap member mendapat 1 SKU "
                f"promo yang biasa ia beli, atau SKU pengganti bila margin PEPITO tidak turun; rasio detektabilitas "
                f"{p['ratio']:.2f} tertinggi; desain {p['design_row']['design']}.")

    return planning_service.choose(plans, rows, gov, as_of,
                                   "Tidak ada promo supplier yang lolos gate relevansi dan ekonomi", describe)
