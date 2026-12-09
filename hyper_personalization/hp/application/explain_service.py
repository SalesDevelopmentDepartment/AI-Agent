from __future__ import annotations

import math

import numpy as np
import pandas as pd

from hp.application.planners import planner_for
from hp.application.dataset_service import build_targeting
from hp.domain.planning.rules import data_gates, top_categories
from hp.domain.targeting import new_product, sku_personal

POPULATION_LABELS = {"app_members": "Member app aktif", "all_members": "Semua member aktif",
                     "members_sample": "Member app aktif + sampel member tanpa app"}


def population_label(info: dict) -> str:
    return POPULATION_LABELS.get(info.get("population"), "Member dalam data")


REASON_LABELS = {
    "no_marketing_consent": "Tidak ada consent penawaran",
    "app_not_active": "App tidak aktif",
    "push_not_reachable": "Push tidak terjangkau",
    "too_few_trips_365": "Kurang dari minimum trip 12 bulan",
    "inactive_recently": "Tidak bertransaksi dalam batas hari terakhir",
    "home_store_lacks_offer_sku": "Toko utama tidak menjual SKU offer",
    "global_holdout": "Global holdout (tidak pernah menerima offer personal)",
    "reserved_winback": "Dialokasikan ke mesin win-back (mulai menjauh)",
    "reserved_promotion": "Dialokasikan ke mesin promosi (masih dalam pola kunjungan)",
    "no_recent_anchor_purchase": "Tidak membeli kategori jangkar dalam batas hari terakhir",
    "already_buys_complement": "Sudah rutin membeli kategori pelengkap",
    "already_buys_category": "Sudah pernah membeli kategori ini dalam 12 bulan",
    "never_buys_complement": "Belum pernah membeli kategori kedua bundle",
    "already_buys_together": "Sudah sering membeli kedua kategori dalam satu transaksi",
    "nba_other_action": "Dialokasikan NBA ke mesin aksi lain pada periode ini",
    "not_regular_buyer": "Belum pembeli rutin kategori ini",
    sku_personal.NO_FAVORITE: "Belum punya SKU favorit (kurang dari 3 hari beli SKU yang sama)",
    sku_personal.NOT_OVERDUE: "SKU favorit belum telat dari jadwal belinya",
    sku_personal.STORE_LACKS: "Toko utama tidak menjual SKU favoritnya",
    sku_personal.MARGIN_FLOOR: "Margin SKU favorit tidak cukup untuk diskon",
    "will_buy_without_offer": "Model: peluang membeli SKU sendiri sangat tinggi, tidak perlu disentuh",
    "unlikely_to_buy_sku": "Model: peluang membeli SKU sangat rendah (ranah win-back)",
    "no_predicted_uplift": "Model uplift: tidak diperkirakan terdorong oleh penawaran",
    "reserved_challenger_test": "Disisihkan untuk uji penantang",
    "served_by_champion_policy": "Dilayani kebijakan juara di produksi",
    new_product.NO_CANDIDATE: "Belum ada produk baru yang relevan (tidak punya belanja rutin atau semua pelengkap sudah dibeli)",
    new_product.NOT_DUE: "Belum mendekati jadwal belanja berikutnya",
    new_product.STORE_LACKS: "Toko utama tidak menjual SKU produk baru yang disarankan",
    new_product.MARGIN_FLOOR: "Margin SKU produk baru tidak cukup untuk diskon",
}


def to_builtin(o):
    if isinstance(o, dict):
        return {str(k): to_builtin(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [to_builtin(v) for v in o]
    if isinstance(o, pd.DataFrame):
        return to_builtin(o.to_dict(orient="records"))
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return str(o.date())
    return o


def overview(ds: dict, lines: pd.DataFrame, info: dict, as_of, cfg: dict, gov: dict, secret: bytes) -> dict:
    as_of = pd.Timestamp(as_of)
    cats = top_categories(lines, as_of, 1)
    first = (sku_personal.CATEGORY if sku_personal.is_sku(cfg) else new_product.CATEGORY
             if new_product.is_new_product(cfg) else (cats[0] if cats else cfg["offer"]["category"]))
    ref = dict(cfg, offer=dict(cfg["offer"], category=first))
    scored, meta = build_targeting(ds, lines, ref, as_of, secret)
    reasons = scored.loc[~scored["eligible"], "ineligible_reason"].value_counts()
    population = population_label(info)
    funnel = [{"step": population, "count": int(len(ds["accounts"]))}]
    remaining = len(ds["accounts"])
    for code, label in REASON_LABELS.items():
        n = int(reasons.get(code, 0))
        if n:
            remaining -= n
            funnel.append({"step": f"Gugur: {label}", "count": -n, "remaining": remaining})
    funnel.append({"step": "Eligible", "count": int(scored["eligible"].sum())})
    funnel.append({"step": "Terpilih targeting (S=1)", "count": int(meta["n_selected_s1"])})
    ident = info.get("identity_share_sales")
    gates = data_gates(info, ident if ident is not None else 1.0, gov)
    pos = lines["net_sales"] > 0
    return to_builtin({
        "as_of": str(as_of.date()),
        "data": {"members": len(ds["accounts"]), "lines": len(lines), "skus": int(lines["sku"].nunique()),
                 "stores": int(lines["store_id"].nunique()), "first_date": str(lines["ts"].min().date()),
                 "last_date": str(lines["ts"].max().date()), "net_sales": float(lines.loc[pos, "net_sales"].sum()),
                 "contribution": float(lines["contribution"].sum()),
                 "margin": float(lines["contribution"].sum() / max(lines.loc[pos, "net_sales"].sum(), 1.0))},
        "quality": info,
        "gates": {"identity_share_sales": ident, "min_identity": gov["min_identity_coverage_sales"],
                  "cogs_imputed": info.get("share_sales_cogs_imputed"), "max_cogs_imputed": gov["max_cogs_imputed_share"],
                  "failures": gates},
        "funnel": funnel, "reference_category": ref["offer"]["category"],
        "targeting": {"policy_version": meta["policy_version"], "top_share": cfg["targeting"]["top_share"],
                      "derived_post_days": meta["derived_post_days"],
                      "score_quantiles": scored.loc[scored["eligible"], "score"].quantile([0.5, 0.8, 0.95]).tolist()},
    })


def plan(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
         excluded: dict | None = None, info: dict | None = None) -> dict:
    ident = (info or {}).get("identity_share_sales")
    fails = data_gates(info or {"share_sales_cogs_imputed": 0.0}, ident if ident is not None else 1.0, gov)
    result = planner_for(base_cfg).plan_cycle(ds, lines, base_cfg, gov, as_of, secret, excluded or {}, fails)
    out = {"status": result["status"], "reasons": result.get("reasons", []), "category": result.get("category"),
           "rationale": result.get("rationale"), "outcome_days": result.get("outcome_days"),
           "next_start": result.get("next_start"), "face_value_max": result.get("face_value_max"),
           "design_row": result.get("design_row"), "candidates": result.get("candidates", [])}
    if result["status"] == "GO":
        out["offer"] = result["cfg"]["offer"]
        out["analysis"] = result["cfg"]["analysis"]
        out["design"] = result["cfg"]["design"]["selected"]
    return to_builtin(out)


def compare(before: dict, after: dict) -> list[dict]:
    b = {r["category"]: r for r in before.get("candidates", [])}
    rows = []
    for r in after.get("candidates", []):
        prev = b.get(r["category"], {})
        rows.append({"category": r["category"], "status_before": prev.get("status"), "status_after": r.get("status"),
                     "ratio_before": prev.get("detectability_ratio"), "ratio_after": r.get("detectability_ratio"),
                     "discount_before": prev.get("discount_pct"), "discount_after": r.get("discount_pct"),
                     "changed": prev.get("status") != r.get("status") or prev.get("discount_pct") != r.get("discount_pct")})
    return rows
