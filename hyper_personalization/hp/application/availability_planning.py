from __future__ import annotations

from hp.application import availability_service, sku_promotion_planning
from hp.domain.availability import recovery

DEFAULTS = {"assumed_max_conversion": 1.0}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("availability") or {})}


def readiness(ds: dict, lines, base_cfg: dict, as_of) -> dict:
    r = recovery.rules(base_cfg)
    st = availability_service.stock_status(ds, as_of, r)
    if not st["available"]:
        return {"ready": False, "reason": f"Data stok belum layak: {st['reason']}", "stock": st}
    _, risk, opts, _ = availability_service.candidates(ds, lines, as_of, r, strict=True)
    n_risk, n_opt = int(risk["account_id"].nunique()), int(opts["account_id"].nunique())
    if n_opt < int(r["min_at_risk"]):
        return {"ready": False, "stock": st, "members_favorite_out": n_risk, "members_with_substitute": n_opt,
                "reason": f"Baru {n_opt} member dengan favorit kosong yang punya pengganti (syarat {int(r['min_at_risk'])})"}
    return {"ready": True, "stock": st, "members_favorite_out": n_risk, "members_with_substitute": n_opt}


def plan_cycle(ds: dict, lines, base_cfg: dict, gov: dict, as_of, secret: bytes, excluded: dict | None = None,
               gate_failures: list[str] | None = None) -> dict:
    if gate_failures:
        return {"status": "NO_GO", "reasons": gate_failures, "candidates": []}
    ready = readiness(ds, lines, base_cfg, as_of)
    if not ready["ready"]:
        return {"status": "NO_GO", "reasons": [ready["reason"]], "candidates": [], "availability": ready}
    out = sku_promotion_planning.search(
        ds, lines, base_cfg, gov, as_of, secret, excluded, gate_failures, recovery.CATEGORY,
        float(rules(gov)["assumed_max_conversion"]),
        "Tidak ada tingkat diskon pengganti yang layak diuji dengan data & batas saat ini",
        "Pemulihan stok sedang berjalan di produksi atau sudah dihentikan")
    out["availability"] = ready
    if out["status"] != "GO":
        return out
    n = lambda v: f"{int(v):,}".replace(",", ".")
    out["rationale"] = (f"Pemulihan stok: {n(ready['members_favorite_out'])} member mendapati SKU favoritnya kosong di "
                        f"toko langganan; {n(ready['members_with_substitute'])} punya kandidat pengganti. Voucher "
                        f"pengganti {out['cfg']['offer']['discount_pct']}% untuk SKU yang tersedia di toko itu dan aman "
                        f"marginnya (terkecil yang lolos uji detektabilitas, rasio {out.pop('ratio'):.2f}); desain "
                        f"{out['design_row']['design']}.")
    return out
