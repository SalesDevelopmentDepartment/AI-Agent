from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from hp.application.dataset_service import historical_frame_full
from hp.domain.contact import nba
from hp.domain.experiment import power
from hp.domain.experiment.sequential import obf_boundaries
from hp.domain.planning import upper_bound
from hp.domain.planning.rules import choose_design, design_dict, next_non_ramadan_start
from hp.domain.shared.calendar import overlaps_ramadan
from hp.domain.targeting import sku_personal

CATEGORY = sku_personal.CATEGORY
NO_LEVEL = "Tidak ada tingkat diskon SKU personal yang layak diuji dengan data & batas saat ini"


def _row(d, status: str, category: str = CATEGORY, **kw) -> dict:
    return {"category": category, "discount_pct": d, "status": status, **kw}


def _cfg(base_cfg: dict, gov: dict, d: float, category: str = CATEGORY) -> dict:
    cfg = copy.deepcopy(base_cfg)
    cfg["offer"].update({"category": category, "unit": sku_personal.UNIT, "discount_pct": d,
                         "max_units_per_voucher": gov["max_units_per_voucher"],
                         "funding_source": cfg["offer"].get("funding_source") or "retailer",
                         "variable_cost_per_assigned_account": gov["variable_cost_per_assigned_account_rp"]})
    cfg["eligibility"]["global_holdout_share"] = gov.get("global_holdout_share")
    cfg["eligibility"]["min_margin_after_discount"] = gov["min_margin_after_discount"]
    return cfg


def _mix(scored: pd.DataFrame) -> dict:
    e = scored[scored["eligible"]]
    if e.empty or "sku_category" not in e:
        return {}
    return {"skus": int(e["sku"].nunique()), "categories": int(e["sku_category"].nunique()),
            "top_categories": e["sku_category"].value_counts().head(5).to_dict()}


def _candidate(ds, lines, base_cfg, gov, as_of, secret, d, crit, category: str = CATEGORY,
               factor: float | None = None) -> tuple[dict, dict | None]:
    cfg = _cfg(base_cfg, gov, d, category)
    info, plan = _assess(ds, lines, cfg, gov, as_of, secret, d, crit, factor)
    if plan is None or not nba.is_queue(ds.get("nba")):
        return info, plan
    margin = float((ds.get("nba") or {}).get("queue_margin", nba.QUEUE_MARGIN))
    f = nba.queue_fraction(info["detectability_ratio"], info["threshold"], info["n_eligible"], margin)
    while f < nba.QUEUE_MIN_SHARE:
        small = copy.deepcopy(cfg)
        small["eligibility"]["queue_fraction"] = f
        info2, plan2 = _assess(ds, lines, small, gov, as_of, secret, d, crit, factor)
        if plan2 is not None and info2["detectability_ratio"] >= info["threshold"] * margin:
            return {**info2, "queue_fraction": f, "n_eligible_full": info["n_eligible"]}, {**plan2, "ratio": plan["ratio"]}
        f = min(1.0, f * nba.QUEUE_STEP)
    return info, plan


def _assess(ds, lines, cfg, gov, as_of, secret, d, crit, factor: float | None = None) -> tuple[dict, dict | None]:
    a = cfg["analysis"]
    cat = cfg["offer"]["category"]
    hist, mh, scored0, m0 = historical_frame_full(ds, lines, cfg, as_of, secret)
    N = int(m0["n_eligible"])
    st = power.stratum_stats(hist) if (hist["s_flag"] == 1).sum() > 2 and (hist["s_flag"] == 0).sum() > 2 else None
    if N < 50 or st is None:
        return _row(d, "populasi terlalu kecil", cat, n_eligible=N), None
    targets = scored0.loc[scored0["eligible"] & (scored0["s_flag"] == 1), ["account_id", "sku"]]
    econ = sku_personal.economics(lines, as_of, targets["sku"].unique())
    price = float(targets["sku"].astype(str).map(econ["unit_price"]).median()) if len(targets) else 0.0
    face = d / 100 * (price if np.isfinite(price) else 0.0) * gov["max_units_per_voucher"]
    cap = gov.get("max_discount_liability_per_cycle_rp")
    budget = int(cap // face) if cap and face > 0 else None
    tb = power.design_table(st, N, cfg["targeting"]["top_share"], cfg["design"]["candidates"], a["alpha"],
                            a["power"], a["n_stages"], gov["variable_cost_per_assigned_account_rp"], budget)
    tb["max_discount_liability"] = tb["vouchers"] * face
    if cap:
        tb = tb[tb["max_discount_liability"] <= cap]
    if tb.empty:
        return _row(d, "tidak ada desain dalam plafon liability", cat, n_eligible=N), None
    row = choose_design(tb)
    if not row["MDE_theta_H"] > 0:
        return _row(d, "data historis tidak cukup untuk menghitung MDE", cat, n_eligible=N), None
    sku_contrib = float(hist.loc[hist["s_flag"] == 1, "y_cat"].mean())
    lift = float(gov.get("assumed_max_category_lift", 1.0))
    upper = upper_bound.effect_sku(lines, targets, as_of, cfg["windows"]["treatment_days"], d,
                                   gov["max_units_per_voucher"])
    if factor is not None:
        plausible, capped = float(factor) * upper, False
    else:
        plausible, capped = upper_bound.gate(lift * sku_contrib, upper, bool(gov.get("upper_bound_gate", True)))
    ratio = plausible / row["MDE_theta_H"]
    ok = ratio >= gov["min_plausible_effect_to_mde"]
    fail = upper_bound.STATUS if capped else "efek realistis tidak terdeteksi (rasio < batas)"
    info = _row(d, "layak" if ok else fail, cat, n_eligible=N, design=row["design"], MDE_theta_H=row["MDE_theta_H"],
                MDE_delta_HL=row["MDE_delta_HL"], plausible_effect=plausible, detectability_ratio=ratio,
                vouchers=row["vouchers"], max_discount_liability=row["max_discount_liability"], upper_bound=upper,
                upper_bound_ratio=upper / row["MDE_theta_H"], face_value=face, avg_unit_price=price,
                category_contribution_s1=sku_contrib, assumed_lift=lift, threshold=gov["min_plausible_effect_to_mde"],
                SE_theta_H=float(row["SE_theta_H"]), z_final=crit, power=a["power"], alpha=a["alpha"],
                n_stages=a["n_stages"], strata={str(k): v for k, v in st.items()}, top_share=cfg["targeting"]["top_share"],
                post_days=m0["derived_post_days"], treatment_days=cfg["windows"]["treatment_days"],
                hist_window=mh["hist_window"], designs=tb.to_dict(orient="records"), **_mix(scored0))
    if not ok:
        return info, None
    cfg["design"]["selected"] = design_dict(row, cfg["design"]["candidates"])
    cfg["analysis"].update({"hurdle_per_account": gov["required_net_return_per_account_rp"],
                            "target_ci_halfwidth": float(row["SE_theta_H"]) * crit * gov["precision_tolerance"],
                            "min_effect_of_interest": float(row["MDE_theta_H"]),
                            "winsor_cap": float(np.quantile(hist["y"], cfg["analysis"].get("winsor_quantile", 0.99)))})
    return info, {"cfg": cfg, "meta_t0": m0, "ratio": ratio, "design_row": row.to_dict(), "face_value_max": face}


def search(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes, excluded: dict | None,
           gate_failures: list[str] | None, category: str, factor: float | None, no_level: str,
           stopped: str) -> dict:
    as_of = pd.Timestamp(as_of)
    if gate_failures:
        return {"status": "NO_GO", "reasons": gate_failures, "candidates": []}
    ex = (excluded or {}).get(category, [])
    if ex == "ALL":
        return {"status": "NO_GO", "reasons": [stopped],
                "candidates": pd.DataFrame([_row(None, "excluded (hasil siklus sebelumnya / produksi)", category)])}
    crit = obf_boundaries(base_cfg["analysis"]["alpha"], base_cfg["analysis"]["n_stages"])[-1]
    rows, plan = [], None
    for d in sorted(gov["allowed_discount_pct"]):
        if d in ex:
            rows.append(_row(d, "dikecualikan hasil siklus sebelumnya", category))
            continue
        info, p = _candidate(ds, lines, base_cfg, gov, as_of, secret, d, crit, category, factor)
        rows.append(info)
        if p is not None:
            plan = p
            break
    table = pd.DataFrame(rows)
    if plan is None:
        return {"status": "NO_GO", "reasons": [no_level], "candidates": table}
    outcome_days = plan["cfg"]["windows"]["treatment_days"] + plan["meta_t0"]["derived_post_days"]
    if gov.get("exclude_ramadan_windows", True) and overlaps_ramadan(as_of, as_of + pd.Timedelta(days=outcome_days)):
        return {"status": "POSTPONE", "reasons": ["Outcome window beririsan dengan Ramadan"],
                "next_start": str(next_non_ramadan_start(as_of, outcome_days).date()), "candidates": table}
    return {"status": "GO", "category": category, "cfg": plan["cfg"], "meta_t0": plan["meta_t0"],
            "design_row": plan["design_row"], "outcome_days": int(outcome_days),
            "face_value_max": plan["face_value_max"], "candidates": table, "ratio": plan["ratio"]}


def plan_cycle(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
               excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    out = search(ds, lines, base_cfg, gov, as_of, secret, excluded, gate_failures, CATEGORY, None, NO_LEVEL,
                 "Promo SKU personal sedang berjalan di produksi atau sudah dihentikan")
    if out["status"] != "GO":
        return out
    d = out["cfg"]["offer"]["discount_pct"]
    out["rationale"] = (f"Promo SKU personal: setiap member mendapat voucher untuk 1 SKU yang paling sering ia beli, "
                        f"hanya bila sedang telat dari jadwal belinya; diskon {d}% (terkecil yang lolos uji "
                        f"detektabilitas, rasio {out.pop('ratio'):.2f}) dan menjaga margin floor per SKU; "
                        f"desain {out['design_row']['design']} (MDE theta_H terkecil).")
    return out
