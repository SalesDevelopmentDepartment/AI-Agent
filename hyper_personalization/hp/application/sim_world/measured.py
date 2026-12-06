from __future__ import annotations

from pathlib import Path

import pandas as pd

from hp.domain.simulation.truth import PROGRAMS, realized

POSITIVE = {"SCALE_UP_CONTROLLED", "STOP_EARLY_EFFICACY", "STOP_IMMATERIAL"}
NEGATIVE = {"STOP_NEGLIGIBLE", "STOP_NEGATIVE", "STOP_EARLY_HARM"}
NEGLIGIBLE = "STOP_NEGLIGIBLE"
STAGES = {"EVALUATE_STAGE1": 1, "EVALUATE_STAGE2": 2}


def _frames(root: Path, name: str, dtype: dict) -> pd.DataFrame:
    parts = [pd.read_csv(p, dtype=dtype) for p in sorted(root.glob(f"*/{name}"))]
    return pd.concat(parts, ignore_index=True).drop_duplicates() if parts else pd.DataFrame()


def assignments(root) -> pd.DataFrame:
    root = Path(root)
    a = _frames(root, "experiment_assignment.csv", {"account_pid": "string", "experiment_id": "string"})
    m = _frames(root, "id_mapping_RESTRICTED.csv", {"account_id": "string", "account_pid": "string"})
    if a.empty or m.empty:
        return pd.DataFrame(columns=["experiment_id", "account_id", "s_flag", "z_offer", "cohort", "targeting_score"])
    m = m.drop_duplicates("account_pid")
    a = a.merge(m, on="account_pid", how="inner")
    keep = [c for c in ("experiment_id", "account_id", "s_flag", "z_offer", "cohort", "targeting_score") if c in a]
    return a[keep].drop_duplicates(["experiment_id", "account_id"])


def true_theta(truth: pd.DataFrame, assign: pd.DataFrame, experiment_id: str, stage: int, as_of) -> float | None:
    a = assign[(assign["experiment_id"] == experiment_id) & (assign["s_flag"] == 1) & (assign["z_offer"] == 1)]
    if stage == 1 and "cohort" in a:
        a = a[a["cohort"].astype(str) == "1"]
    if a.empty:
        return None
    t = realized(truth[truth["experiment_id"] == experiment_id], as_of)
    t = t[t["account_id"].isin(set(a["account_id"]))]
    value = (t["true_net_rp"] + t["channel_cost_rp"]).sum() if len(t) else 0.0
    return float(value) / len(a)


def plans(state: dict) -> dict[str, dict]:
    out = {}
    for r in state.get("registry") or []:
        d = r.get("design") or {}
        out[r.get("experiment_id")] = {"mei": d.get("MDE_theta_H"), "hurdle": float(d.get("hurdle_per_account") or 0.0)}
    return out


def correct(decision: str, true: float | None, plan: dict | None) -> bool | None:
    if true is None:
        return None
    hurdle = (plan or {}).get("hurdle", 0.0)
    if decision in POSITIVE:
        return true > hurdle
    if decision == NEGLIGIBLE:
        mei = (plan or {}).get("mei")
        return true < hurdle + (float(mei) if mei is not None else 0.0)
    return true <= hurdle


def compare(truth: pd.DataFrame, roots: dict[str, str], states: dict[str, dict]) -> dict:
    rows, decisions, planned = [], [], {}
    for program, root in roots.items():
        st = states.get(program) or {}
        planned.update(plans(st))
        assign = assignments(root)
        code = PROGRAMS.get(program, program)
        for h in st.get("history", []):
            if h.get("event") in STAGES and h.get("theta_H_net") is not None:
                stage = STAGES[h["event"]]
                true = true_theta(truth, assign, h["experiment_id"], stage, pd.Timestamp(h["date"]))
                ci = h.get("ci") or [None, None]
                rows.append({"program": code, "experiment_id": h["experiment_id"], "date": h["date"], "stage": stage,
                             "measured": float(h["theta_H_net"]), "ci_low": ci[0], "ci_high": ci[1],
                             "true": true, "decision": h.get("decision"),
                             "covered": (true is not None and ci[0] is not None and ci[0] <= true <= ci[1])})
            if h.get("event") == "DECISION" and h.get("decision") in POSITIVE | NEGATIVE:
                decisions.append({"program": code, "experiment_id": h["experiment_id"], "date": h["date"],
                                  "decision": h["decision"]})
    final = {r["experiment_id"]: r for r in rows}
    for d in decisions:
        r = final.get(d["experiment_id"])
        d["true"] = r["true"] if r else None
        p = planned.get(d["experiment_id"]) or {}
        d["mei"] = p.get("mei")
        d["correct"] = correct(d["decision"], d["true"], p)
    judged = [d for d in decisions if d["correct"] is not None]
    covered = [r for r in rows if r["true"] is not None and r["ci_low"] is not None]
    return {"evaluations": rows, "decisions": decisions,
            "accuracy": (sum(d["correct"] for d in judged) / len(judged)) if judged else None,
            "coverage": (sum(r["covered"] for r in covered) / len(covered)) if covered else None,
            "judged": len(judged)}
