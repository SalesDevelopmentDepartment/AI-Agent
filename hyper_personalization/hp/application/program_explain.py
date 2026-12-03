from __future__ import annotations

import copy

import pandas as pd

from hp.application.dataset_service import account_profile, build_targeting
from hp.application.explain_service import REASON_LABELS, to_builtin
from hp.application.planners import planner_for
from hp.domain.planning.rules import data_gates

EXTRA_LABELS = {
    "no_recent_anchor_purchase": "Tidak membeli kategori jangkar baru-baru ini",
    "already_buys_complement": "Sudah rutin membeli kategori pelengkap",
    "already_buys_category": "Sudah pernah membeli kategori baru ini",
    "never_buys_complement": "Tidak pernah membeli kategori pelengkap",
    "already_buys_together": "Sudah biasa membeli keduanya bersamaan",
    "not_regular_buyer": "Belum rutin membeli kategori ini",
    "near_certain_buyer": "Hampir pasti membeli tanpa voucher",
    "nba_other_action": "Dialokasikan ke mesin aksi lain (NBA)",
    "global_holdout": "Global holdout",
}


def _cfg(cfg: dict, gov: dict) -> dict:
    c = copy.deepcopy(cfg)
    c["eligibility"]["global_holdout_share"] = gov.get("global_holdout_share")
    return c


def plan(ds: dict, lines: pd.DataFrame, info: dict, as_of, cfg: dict, gov: dict, secret: bytes) -> dict:
    ident = info.get("identity_share_sales")
    fails = data_gates(info, ident if ident is not None else 1.0, gov)
    out = planner_for(cfg).plan_cycle(ds, lines, cfg, gov, pd.Timestamp(as_of), secret, {}, fails)
    chosen = out.get("cfg") or {}
    return {"status": out["status"], "reasons": out.get("reasons", []), "rationale": out.get("rationale"),
            "candidates": to_builtin(out.get("candidates")) or [], "design_row": to_builtin(out.get("design_row")),
            "face_value_max": out.get("face_value_max"), "category": out.get("category"),
            "discount_pct": chosen.get("offer", {}).get("discount_pct"), "program": cfg.get("program"),
            "threshold": gov["min_plausible_effect_to_mde"], "upper_bound_gate": bool(gov.get("upper_bound_gate", True)),
            "_cfg": chosen or None}


def audience(ds: dict, lines: pd.DataFrame, info: dict, as_of, cfg: dict, gov: dict, secret: bytes,
             chosen: dict | None = None) -> dict:
    as_of = pd.Timestamp(as_of)
    c = _cfg(chosen or cfg, gov)
    if not c["offer"].get("category"):
        return {"as_of": str(as_of.date()), "funnel": [{"step": "Member dalam data", "count": int(len(ds["accounts"]))}],
                "available": False}
    scored, meta = build_targeting(ds, lines, c, as_of, secret)
    reasons = scored.loc[~scored["eligible"], "ineligible_reason"].value_counts()
    population = "Member app aktif (populasi kanal)" if info.get("population") == "app_members" else "Member dalam data"
    labels = {**REASON_LABELS, **EXTRA_LABELS}
    funnel = [{"step": population, "count": int(len(ds["accounts"]))}]
    funnel += [{"step": f"Gugur: {labels.get(code, code)}", "count": -int(n)} for code, n in reasons.items() if n]
    funnel += [{"step": "Eligible", "count": int(scored["eligible"].sum())},
               {"step": "Terpilih targeting (S=1)", "count": int(meta["n_selected_s1"])}]
    e = scored[scored["eligible"]]
    s1 = (e["s_flag"] == 1).to_numpy()
    value = account_profile(lines, as_of).set_index("account_id")["contribution_365"].reindex(e["account_id"])
    return {"as_of": str(as_of.date()), "available": True, "funnel": funnel, "category": c["offer"]["category"],
            "targeting": {"top_share": c["targeting"]["top_share"], "policy_version": meta["policy_version"],
                          "derived_post_days": meta["derived_post_days"],
                          "value_target": float(value[s1].median()) if s1.any() else 0.0,
                          "value_other": float(value[~s1].median()) if (~s1).any() else 0.0}}
