from __future__ import annotations

from pathlib import Path

import pandas as pd

from hp.domain.simulation.truth import PROGRAMS

CANDIDATES = "data_science__category_candidates.csv"
CAND_COLS = ["category", "anchor", "discount_pct", "n_eligible", "plausible_effect", "MDE_theta_H",
             "detectability_ratio", "status", "supplier", "funded_share", "n_skus", "n_skus_margin_ok",
             "skus_below_floor"]
ACTIVE_KEYS = ("experiment_id", "category", "t0_c1", "c1_end", "t0_c2", "c2_end", "post_days", "n_target_s1",
               "face_value_max", "rationale")


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    return None if pd.isna(f) else f


TEXT = {"category", "status", "anchor", "supplier", "skus_below_floor"}


def _cell(k, v):
    if k in TEXT:
        return None if pd.isna(v) else str(v)
    return _num(v)


def candidates(root) -> dict:
    plans = sorted(Path(root).glob(f"*_plan/{CANDIDATES}"))
    if not plans:
        return {"date": None, "rows": []}
    df = pd.read_csv(plans[-1])
    keep = [c for c in CAND_COLS if c in df.columns]
    rows = [{k: _cell(k, v) for k, v in r.items()} for r in df[keep].to_dict(orient="records")]
    return {"date": plans[-1].parent.name[:10], "rows": rows}


def _active(a: dict | None) -> dict | None:
    if not a:
        return None
    out = {k: a.get(k) for k in ACTIVE_KEYS}
    cfg = a.get("cfg") or {}
    out.update({"discount_pct": (cfg.get("offer") or {}).get("discount_pct"),
                "design": (a.get("design_row") or {}).get("design"), "ml": a.get("ml"),
                "last_estimate": a.get("last_estimate"), "projection": a.get("projection"),
                "ladder": [{k: s.get(k) for k in ("cohort", "t0", "due", "sent", "vouchers", "returned")}
                           for s in a.get("ladder") or []]})
    return out


def _experiments(state: dict) -> list[dict]:
    out = []
    for e in state.get("registry") or []:
        res, lr = e.get("result") or {}, e.get("learning") or {}
        out.append({"experiment_id": e.get("experiment_id"), "category": e.get("category"),
                    "registered_at": e.get("registered_at"), "status": e.get("status"),
                    "decision": res.get("decision"), "decided_at": res.get("date"), "est": res.get("est"),
                    "ci": res.get("ci"), "discount_pct": lr.get("discount_pct") or (e.get("design") or {}).get("discount_pct"),
                    "ml_phase": e.get("ml_phase"), "evaluation": e.get("evaluation") or {}})
    return out


def _production(state: dict) -> list[dict]:
    keep = ("experiment_id", "category", "since", "ml_phase", "est", "ci", "excluded_segments", "next_rollout")
    live = [{**{k: p.get(k) for k in keep}, "role": "juara"} for p in state.get("production") or []]
    gone = [{**{k: p.get(k) for k in keep}, "role": "dipensiunkan", "retired": p.get("retired"),
             "replaced_by": p.get("replaced_by")} for p in state.get("retired_production") or []]
    return live + gone


def build(roots: dict[str, str], states: dict[str, dict]) -> dict:
    out = {}
    for program, root in roots.items():
        st = states.get(program) or {}
        out[PROGRAMS.get(program, program)] = {
            "program": program, "status": st.get("status"), "active": _active(st.get("active")),
            "experiments": _experiments(st), "production": _production(st), "candidates": candidates(root),
            "ppi": st.get("ppi") or {},
            "sow": st.get("sow") or {},
            "lco": st.get("lco") or {},
            "mom": st.get("mom") or {},
            "nbo": {k: v for k, v in (st.get("nbo") or {}).items() if k != "weights"},
            "excluded": st.get("excluded") or {}}
    return out
