from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from hp.application import winback_planning
from hp.application.dataset_service import account_profile, build_targeting
from hp.application.explain_service import REASON_LABELS, to_builtin
from hp.domain.planning.rules import data_gates
from hp.domain.winback import segments
from hp.domain.winback.policy import STILL_ACTIVE

RECENCY_BINS = [(30, 59), (60, 89), (90, 119), (120, 149), (150, 180)]


def _labels(cfg: dict) -> dict:
    e = cfg["eligibility"]
    out = {k: v for k, v in REASON_LABELS.items() if k != "home_store_lacks_offer_sku"}
    out["inactive_recently"] = f"Tidak datang lebih dari {e['max_lapse_days']} hari (sudah hilang)"
    out[STILL_ACTIVE] = f"Masih aktif: kunjungan terakhir kurang dari {e['min_lapse_days']} hari"
    if e.get("min_lapse_ratio") is not None:
        out[segments.NOT_LAPSED] = f"Masih dalam irama kunjungannya (rasio jeda < {e['min_lapse_ratio']}x)"
    return out


def targeting_cfg(cfg: dict, gov: dict) -> dict:
    c = copy.deepcopy(cfg)
    c["eligibility"]["global_holdout_share"] = gov.get("global_holdout_share")
    return c


def audience(ds: dict, lines: pd.DataFrame, info: dict, as_of, cfg: dict, gov: dict, secret: bytes) -> dict:
    as_of = pd.Timestamp(as_of)
    c = targeting_cfg(cfg, gov)
    scored, meta = build_targeting(ds, lines, c, as_of, secret)
    reasons = scored.loc[~scored["eligible"], "ineligible_reason"].value_counts()
    population = "Member app aktif (populasi kanal)" if info.get("population") == "app_members" else "Member dalam data"
    funnel = [{"step": population, "count": int(len(ds["accounts"]))}]
    for code, label in _labels(c).items():
        n = int(reasons.get(code, 0))
        if n:
            funnel.append({"step": f"Gugur: {label}", "count": -n})
    funnel += [{"step": "Mulai menjauh (eligible)", "count": int(scored["eligible"].sum())},
               {"step": "Terpilih targeting (S=1)", "count": int(meta["n_selected_s1"])}]
    e = scored[scored["eligible"]]
    prof = account_profile(lines, as_of).set_index("account_id")
    rec = prof["recency_days"].reindex(e["account_id"])
    s1 = e["s_flag"] == 1
    bins = [{"label": f"{lo}–{hi} hari", "eligible": int(rec.between(lo, hi).sum()),
             "target": int(rec[s1.to_numpy()].between(lo, hi).sum())} for lo, hi in RECENCY_BINS]
    value = prof["contribution_365"].reindex(e["account_id"])
    t = c["targeting"]
    return {"as_of": str(as_of.date()), "funnel": funnel, "recency": bins,
            "targeting": {"top_share": t["top_share"], "policy_version": meta["policy_version"],
                          "overdue_gain": t["overdue_gain"], "derived_post_days": meta["derived_post_days"],
                          "min_lapse_days": c["eligibility"]["min_lapse_days"],
                          "max_lapse_days": c["eligibility"]["max_lapse_days"],
                          "overdue_quantiles": [float(x) for x in np.nan_to_num(
                              e.loc[s1, "overdue_ratio"].quantile([0.25, 0.5, 0.75]).to_numpy())],
                          "value_target": float(value[s1.to_numpy()].median()) if s1.any() else 0.0,
                          "value_other": float(value[~s1.to_numpy()].median()) if (~s1).any() else 0.0}}


def plan(ds: dict, lines: pd.DataFrame, info: dict, as_of, cfg: dict, gov: dict, secret: bytes) -> dict:
    ident = info.get("identity_share_sales")
    fails = data_gates(info, ident if ident is not None else 1.0, gov)
    out = winback_planning.plan_cycle(ds, lines, cfg, gov, as_of, secret, {}, fails)
    wb = winback_planning.rules(gov)
    return {"status": out["status"], "reasons": out.get("reasons", []), "rationale": out.get("rationale"),
            "candidates": to_builtin(out.get("candidates")) or [], "design_row": to_builtin(out.get("design_row")),
            "face_value_max": out.get("face_value_max"), "outcome_days": out.get("outcome_days"),
            "discount_pct": (out.get("cfg") or {}).get("offer", {}).get("discount_pct"),
            "max_discount_rp": wb["max_discount_rp"], "assumed_max_lift": wb["assumed_max_lift"],
            "threshold": gov["min_plausible_effect_to_mde"], "upper_bound_gate": bool(gov.get("upper_bound_gate", True))}
