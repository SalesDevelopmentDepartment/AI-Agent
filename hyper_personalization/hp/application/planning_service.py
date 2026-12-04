from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from hp.application.dataset_service import historical_frame_full
from hp.domain.contact import nba
from hp.domain.experiment import power
from hp.domain.experiment.sequential import obf_boundaries
from hp.domain.planning import upper_bound
from hp.domain.planning.rules import (category_economics, choose_design, design_dict, margin_after_discount,
                                      next_non_ramadan_start, top_categories)
from hp.domain.shared.calendar import overlaps_ramadan


def critical_value(base_cfg: dict) -> float:
    a = base_cfg["analysis"]
    return obf_boundaries(a["alpha"], a["n_stages"])[-1]


def evaluate(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes, c: str, ex,
             crit: float, extra: dict | None = None) -> tuple[dict, dict | None]:
    a = base_cfg["analysis"]
    tag = {k: v for k, v in (extra or {}).items() if k not in ("cfg", "offer", "discounts")}
    mscale = float((extra or {}).get("margin_discount_scale", 1.0))
    if ex == "ALL":
        return {"category": c, **tag, "status": "excluded (hasil siklus sebelumnya / produksi)"}, None
    eco = category_economics(lines, as_of, c)
    feasible = [d for d in sorted((extra or {}).get("discounts", gov["allowed_discount_pct"]))
                if margin_after_discount(eco["margin"], d * mscale) >= gov["min_margin_after_discount"]
                and d not in (ex or [])]
    if not feasible:
        return {"category": c, **tag, "margin": eco["margin"], "feasible_discounts": [],
                "status": "tidak ada diskon yang menjaga margin floor"}, None
    d = feasible[0]
    cfg = copy.deepcopy(base_cfg)
    cfg.update((extra or {}).get("cfg", {}))
    cfg["offer"].update({"category": c, "discount_pct": d, "max_units_per_voucher": gov["max_units_per_voucher"],
                         "funding_source": cfg["offer"].get("funding_source") or "retailer",
                         "variable_cost_per_assigned_account": gov["variable_cost_per_assigned_account_rp"]})
    cfg["offer"].update((extra or {}).get("offer", {}))
    cfg["eligibility"]["global_holdout_share"] = gov.get("global_holdout_share")
    info, plan = _assess(ds, lines, cfg, gov, as_of, secret, c, d, eco, extra, tag, mscale, a, crit, feasible)
    if plan is None or not nba.is_queue(ds.get("nba")):
        return info, plan
    margin = float((ds.get("nba") or {}).get("queue_margin", nba.QUEUE_MARGIN))
    f = nba.queue_fraction(info["detectability_ratio"], info["threshold"], info["n_eligible"], margin)
    while f < nba.QUEUE_MIN_SHARE:
        small = copy.deepcopy(cfg)
        small["eligibility"]["queue_fraction"] = f
        info2, plan2 = _assess(ds, lines, small, gov, as_of, secret, c, d, eco, extra, tag, mscale, a, crit, feasible)
        if plan2 is not None and info2["detectability_ratio"] >= info["threshold"] * margin:
            return ({**info2, "queue_fraction": f, "n_eligible_full": info["n_eligible"]},
                    {**plan2, "ratio": plan["ratio"]})
        f = min(1.0, f * nba.QUEUE_STEP)
    return info, plan


def _assess(ds: dict, lines: pd.DataFrame, cfg: dict, gov: dict, as_of, secret: bytes, c: str, d, eco: dict,
            extra: dict | None, tag: dict, mscale: float, a: dict, crit: float,
            feasible: list) -> tuple[dict, dict | None]:
    hist, mh, scored0, m0 = historical_frame_full(ds, lines, cfg, as_of, secret)
    N = int(m0["n_eligible"])
    st = power.stratum_stats(hist) if (hist["s_flag"] == 1).sum() > 2 and (hist["s_flag"] == 0).sum() > 2 else None
    if N < 50 or st is None:
        return {"category": c, **tag, "margin": eco["margin"], "n_eligible": N, "status": "populasi terlalu kecil"}, None
    face = d * mscale / 100 * eco["avg_unit_price"] * gov["max_units_per_voucher"]
    cap = gov.get("max_discount_liability_per_cycle_rp")
    budget = int(cap // face) if cap and face > 0 else None
    tb = power.design_table(st, N, cfg["targeting"]["top_share"], cfg["design"]["candidates"], a["alpha"],
                            a["power"], a["n_stages"], gov["variable_cost_per_assigned_account_rp"], budget)
    tb["max_discount_liability"] = tb["vouchers"] * face
    if cap:
        tb = tb[tb["max_discount_liability"] <= cap]
    if tb.empty:
        return {"category": c, **tag, "n_eligible": N, "status": "tidak ada desain dalam plafon liability"}, None
    row = choose_design(tb)
    cat_contrib = float(hist.loc[hist["s_flag"] == 1, "y_cat"].mean())
    lift = float(gov.get("assumed_max_category_lift", 1.0))
    targets = scored0.loc[scored0["eligible"] & (scored0["s_flag"] == 1), "account_id"]
    scale = float((extra or {}).get("upper_discount_scale", 1.0))
    upper = upper_bound.effect(lines, targets, c, as_of, cfg["windows"]["treatment_days"], d * scale,
                               gov["max_units_per_voucher"], new_trip=bool((extra or {}).get("upper_new_trip", True)))
    factor = (extra or {}).get("upper_factor")
    if factor is not None:
        plausible, capped = float(factor) * upper, False
    else:
        plausible, capped = upper_bound.gate(lift * cat_contrib, upper, bool(gov.get("upper_bound_gate", True)))
    ratio = plausible / row["MDE_theta_H"] if row["MDE_theta_H"] > 0 else 0.0
    ok = ratio >= gov["min_plausible_effect_to_mde"]
    fail = upper_bound.STATUS if capped else "efek realistis tidak terdeteksi (rasio < batas)"
    info = {"category": c, **tag, "margin": eco["margin"], "discount_pct": d, "n_eligible": N,
            "design": row["design"], "MDE_theta_H": row["MDE_theta_H"], "MDE_delta_HL": row["MDE_delta_HL"],
            "plausible_effect": plausible, "detectability_ratio": ratio, "vouchers": row["vouchers"],
            "max_discount_liability": row["max_discount_liability"], "upper_bound": upper,
            "upper_bound_gate": bool(gov.get("upper_bound_gate", True)),
            "upper_bound_ratio": upper / row["MDE_theta_H"] if row["MDE_theta_H"] > 0 else 0.0,
            "status": "layak" if ok else fail,
            "feasible_discounts": feasible, "margin_after_discount": margin_after_discount(eco["margin"], d * mscale),
            "avg_unit_price": eco["avg_unit_price"], "face_value": face,
            "category_contribution_s1": cat_contrib, "assumed_lift": lift,
            "threshold": gov["min_plausible_effect_to_mde"], "SE_theta_H": float(row["SE_theta_H"]),
            "z_final": crit, "power": a["power"], "alpha": a["alpha"], "n_stages": a["n_stages"],
            "strata": {str(k): v for k, v in st.items()}, "top_share": cfg["targeting"]["top_share"],
            "post_days": m0["derived_post_days"], "treatment_days": cfg["windows"]["treatment_days"],
            "hist_window": mh["hist_window"], "designs": tb.to_dict(orient="records")}
    if not ok:
        return info, None
    cfg["design"]["selected"] = design_dict(row, cfg["design"]["candidates"])
    cfg["analysis"].update({"hurdle_per_account": gov["required_net_return_per_account_rp"],
                            "target_ci_halfwidth": float(row["SE_theta_H"]) * crit * gov["precision_tolerance"],
                            "min_effect_of_interest": float(row["MDE_theta_H"]),
                            "winsor_cap": float(np.quantile(hist["y"], cfg["analysis"].get("winsor_quantile", 0.99)))})
    return info, {"category": c, "cfg": cfg, "meta_t0": m0, "ratio": ratio, "design_row": row.to_dict(),
                  "face_value_max": face}


def choose(plans: dict, rows: list[dict], gov: dict, as_of, empty_reason: str, describe) -> dict:
    table = pd.DataFrame(rows)
    if not plans:
        return {"status": "NO_GO", "reasons": [empty_reason], "candidates": table}
    key = max(plans, key=lambda k: plans[k]["ratio"])
    p = plans[key]
    outcome_days = p["cfg"]["windows"]["treatment_days"] + p["meta_t0"]["derived_post_days"]
    if gov.get("exclude_ramadan_windows", True) and overlaps_ramadan(as_of, as_of + pd.Timedelta(days=outcome_days)):
        return {"status": "POSTPONE", "reasons": ["Outcome window beririsan dengan Ramadan"],
                "next_start": str(next_non_ramadan_start(as_of, outcome_days).date()), "candidates": table}
    return {"status": "GO", "category": p["category"], "cfg": p["cfg"], "meta_t0": p["meta_t0"],
            "design_row": p["design_row"], "outcome_days": int(outcome_days),
            "face_value_max": p["face_value_max"], "candidates": table, "rationale": describe(key, p)}


def plan_cycle(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
               excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    as_of = pd.Timestamp(as_of)
    excluded = excluded or {}
    if gate_failures:
        return {"status": "NO_GO", "reasons": gate_failures, "candidates": []}
    crit = critical_value(base_cfg)
    rows, plans = [], {}
    for c in top_categories(lines, as_of, gov.get("max_candidate_categories")):
        info, plan = evaluate(ds, lines, base_cfg, gov, as_of, secret, c, excluded.get(c, []), crit)
        rows.append(info)
        if plan is not None:
            plans[c] = plan

    def describe(c, p):
        return (f"Kategori '{c}' dipilih: rasio detektabilitas {p['ratio']:.2f} tertinggi; "
                f"diskon {p['cfg']['offer']['discount_pct']}% (terkecil yang menjaga margin floor); "
                f"desain {p['design_row']['design']} (MDE theta_H terkecil).")

    return choose(plans, rows, gov, as_of, "Tidak ada kategori yang layak diuji dengan data & batas saat ini", describe)
