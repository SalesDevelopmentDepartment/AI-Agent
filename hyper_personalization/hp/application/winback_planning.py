from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from hp.application.dataset_service import account_profile, historical_frame_full
from hp.domain.experiment import power
from hp.domain.experiment.sequential import obf_boundaries
from hp.domain.planning import upper_bound
from hp.domain.planning.rules import choose_design, design_dict, margin_after_discount, next_non_ramadan_start
from hp.domain.shared.calendar import overlaps_ramadan
from hp.domain.winback import segments
from hp.domain.winback.policy import ALL_CATEGORY, basket_face_value

DEFAULTS = {"assumed_max_lift": 0.3, "max_discount_rp": 25000, "allowed_discount_pct": None}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **segments.DEFAULTS, **(gov.get("winback") or {})}


def store_margin(lines: pd.DataFrame, as_of) -> float:
    as_of = pd.Timestamp(as_of)
    m = (lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=365)) & (lines["qty"] > 0)
    sales = lines.loc[m, "net_sales"].sum()
    return float(lines.loc[m, "contribution"].sum() / sales) if sales > 0 else 0.0


def _row(d: float, margin: float, status: str, **kw) -> dict:
    return {"category": ALL_CATEGORY, "discount_pct": d, "margin": margin, "status": status, **kw}


def _candidate(ds, lines, base_cfg, gov, wb, as_of, secret, d, margin, crit) -> tuple[dict, dict | None]:
    a = base_cfg["analysis"]
    cfg = copy.deepcopy(base_cfg)
    cfg["offer"].update({"category": ALL_CATEGORY, "discount_pct": d, "max_units_per_voucher": 1,
                         "max_discount_rp": wb["max_discount_rp"],
                         "voucher_share": wb["voucher_share_of_6m_margin"],
                         "funding_source": cfg["offer"].get("funding_source") or "retailer",
                         "variable_cost_per_assigned_account": gov["variable_cost_per_assigned_account_rp"]})
    cfg["eligibility"]["global_holdout_share"] = gov.get("global_holdout_share")
    hist, mh, scored0, m0 = historical_frame_full(ds, lines, cfg, as_of, secret)
    N = int(m0["n_eligible"])
    st = power.stratum_stats(hist) if (hist["s_flag"] == 1).sum() > 2 and (hist["s_flag"] == 0).sum() > 2 else None
    if N < 50 or st is None:
        return _row(d, margin, "populasi terlalu kecil", n_eligible=N), None
    targets = scored0.loc[scored0["eligible"] & (scored0["s_flag"] == 1), "account_id"]
    prof = account_profile(lines, as_of).set_index("account_id")
    face = basket_face_value(prof["avg_basket_365"].reindex(targets), d, wb["max_discount_rp"])
    if "allowance_rp" in scored0:
        allow = scored0.loc[scored0["eligible"] & (scored0["s_flag"] == 1), "allowance_rp"]
        face = min(face, float(allow.median())) if len(allow) else face
    cap = gov.get("max_discount_liability_per_cycle_rp")
    budget = int(cap // face) if cap and face > 0 else None
    tb = power.design_table(st, N, cfg["targeting"]["top_share"], cfg["design"]["candidates"], a["alpha"],
                            a["power"], a["n_stages"], gov["variable_cost_per_assigned_account_rp"], budget)
    tb["max_discount_liability"] = tb["vouchers"] * face
    if cap:
        tb = tb[tb["max_discount_liability"] <= cap]
    if tb.empty:
        return _row(d, margin, "tidak ada desain dalam plafon liability", n_eligible=N), None
    row = choose_design(tb)
    if not row["MDE_theta_H"] > 0:
        return _row(d, margin, "data historis tidak cukup untuk menghitung MDE", n_eligible=N), None
    base_y = float(hist.loc[hist["s_flag"] == 1, "y"].mean())
    upper = upper_bound.effect(lines, targets, ALL_CATEGORY, as_of, cfg["windows"]["treatment_days"], d, 1,
                               wb["max_discount_rp"])
    plausible, capped = upper_bound.gate(float(wb["assumed_max_lift"]) * max(base_y, 0.0), upper,
                                         bool(gov.get("upper_bound_gate", True)))
    ratio = plausible / row["MDE_theta_H"] if row["MDE_theta_H"] > 0 else 0.0
    ok = ratio >= gov["min_plausible_effect_to_mde"]
    fail = upper_bound.STATUS if capped else "efek realistis tidak terdeteksi (rasio < batas)"
    info = _row(d, margin, "layak" if ok else fail,
                n_eligible=N, design=row["design"], MDE_theta_H=row["MDE_theta_H"], MDE_delta_HL=row["MDE_delta_HL"],
                plausible_effect=plausible, detectability_ratio=ratio, vouchers=row["vouchers"],
                upper_bound=upper, upper_bound_ratio=upper / row["MDE_theta_H"] if row["MDE_theta_H"] > 0 else 0.0,
                max_discount_liability=row["max_discount_liability"], face_value=face,
                margin_after_discount=margin_after_discount(margin, d), target_contribution_s1=base_y,
                assumed_lift=float(wb["assumed_max_lift"]), threshold=gov["min_plausible_effect_to_mde"],
                SE_theta_H=float(row["SE_theta_H"]), z_final=crit, top_share=cfg["targeting"]["top_share"],
                post_days=m0["derived_post_days"], treatment_days=cfg["windows"]["treatment_days"],
                hist_window=mh["hist_window"], designs=tb.to_dict(orient="records"))
    if not ok:
        return info, None
    cfg["design"]["selected"] = design_dict(row, cfg["design"]["candidates"])
    cfg["analysis"].update({"hurdle_per_account": gov["required_net_return_per_account_rp"],
                            "target_ci_halfwidth": float(row["SE_theta_H"]) * crit * gov["precision_tolerance"],
                            "min_effect_of_interest": float(row["MDE_theta_H"]),
                            "winsor_cap": float(np.quantile(hist["y"], cfg["analysis"].get("winsor_quantile", 0.99)))})
    return info, {"cfg": cfg, "meta_t0": m0, "ratio": ratio, "design_row": row.to_dict(), "face_value_max": face}


def plan_cycle(ds: dict, lines: pd.DataFrame, base_cfg: dict, gov: dict, as_of, secret: bytes,
               excluded: dict | None = None, gate_failures: list[str] | None = None) -> dict:
    as_of = pd.Timestamp(as_of)
    if gate_failures:
        return {"status": "NO_GO", "reasons": gate_failures, "candidates": []}
    wb = rules(gov)
    ex = (excluded or {}).get(ALL_CATEGORY, [])
    if ex == "ALL":
        return {"status": "NO_GO", "reasons": ["Win-back sedang berjalan di produksi atau sudah dihentikan"],
                "candidates": pd.DataFrame([_row(None, None, "excluded (hasil siklus sebelumnya / produksi)")])}
    margin = store_margin(lines, as_of)
    crit = obf_boundaries(base_cfg["analysis"]["alpha"], base_cfg["analysis"]["n_stages"])[-1]
    allowed = sorted(wb["allowed_discount_pct"] or gov["allowed_discount_pct"])
    feasible = [d for d in allowed if margin_after_discount(margin, d) >= gov["min_margin_after_discount"] and d not in ex]
    rows, plan = [], None
    for d in allowed:
        if d not in feasible:
            rows.append(_row(d, margin, "dikecualikan hasil siklus sebelumnya" if d in ex else
                             "diskon melanggar margin floor"))
            continue
        info, p = _candidate(ds, lines, base_cfg, gov, wb, as_of, secret, d, margin, crit)
        rows.append(info)
        if p is not None:
            plan = p
            break
    table = pd.DataFrame(rows)
    if plan is None:
        return {"status": "NO_GO", "reasons": ["Tidak ada tingkat diskon win-back yang layak diuji dengan data & batas saat ini"],
                "candidates": table}
    outcome_days = plan["cfg"]["windows"]["treatment_days"] + plan["meta_t0"]["derived_post_days"]
    if gov.get("exclude_ramadan_windows", True) and overlaps_ramadan(as_of, as_of + pd.Timedelta(days=outcome_days)):
        return {"status": "POSTPONE", "reasons": ["Outcome window beririsan dengan Ramadan"],
                "next_start": str(next_non_ramadan_start(as_of, outcome_days).date()), "candidates": table}
    d = plan["cfg"]["offer"]["discount_pct"]
    return {"status": "GO", "category": ALL_CATEGORY, "cfg": plan["cfg"], "meta_t0": plan["meta_t0"],
            "design_row": plan["design_row"], "outcome_days": int(outcome_days),
            "face_value_max": plan["face_value_max"], "candidates": table,
            "rationale": (f"Win-back: diskon {d}% (terkecil yang menjaga margin floor dan lolos uji detektabilitas, "
                          f"rasio {plan['ratio']:.2f}); voucher semua kategori dengan perkiraan potongan "
                          f"Rp{plan['face_value_max']:,.0f} per voucher (batas Rp{wb['max_discount_rp']:,.0f}); "
                          f"desain {plan['design_row']['design']} (MDE theta_H terkecil).")}
