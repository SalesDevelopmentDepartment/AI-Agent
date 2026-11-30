from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from hp.application.bia_backtest_service import RESULT_FILE
from hp.application.explain_service import to_builtin
from hp.application.mlops_service import FEATURES, model_card

EVENTS = {"GUARDRAIL_STORE_BLOCK", "GUARDRAIL_UNMONITORED", "DECISION", "DELIVERY_ALERT", "CONTAMINATION",
          "EXPOSURE_UNMONITORED", "FAIRNESS_CHECK", "POLICY_REGISTERED", "DRIFT_CHECK", "DRIFT_ALERT", "HOLDOUT_EVAL",
          "PRODUCTION_STOP", "PRODUCTION_ROLLOUT", "LAUNCH", "DATA_STALE", "DATA_RECOVERED",
          "PRODUCTION_STORE_BLOCK", "PRODUCTION_GUARDRAIL_UNMONITORED", "PORTFOLIO_EVAL", "BIA_TUNED", "FAIRNESS_BENEFIT",
          "CONTACT_CAP_BREACH", "GUARDRAIL_STORE_RELEASE", "PRODUCTION_STORE_RELEASE",
          "GUARDRAIL_STOCKOUT_SYSTEMIC"}


def _run_dir(state_dir: Path, run: str | None) -> Path | None:
    if not run:
        return None
    p = Path(run)
    if p.is_dir():
        return p
    q = state_dir / p.name
    return q if q.is_dir() else None


def _fairness_table(state_dir: Path, run: str | None) -> list:
    d = _run_dir(state_dir, run)
    f = d / "data_science__fairness.csv" if d else None
    if not f or not f.exists():
        return []
    cols = ["dimension", "group", "n_members", "coverage_rate", "n_eligible", "access_rate", "access_ratio", "flagged"]
    t = pd.read_csv(f)
    return to_builtin(t[[c for c in cols if c in t.columns]])


def _registry(state: dict) -> list:
    out = []
    for e in reversed(state.get("registry", [])):
        out.append({"experiment_id": e["experiment_id"], "category": e["category"],
                    "policy_version": e["policy_version"], "status": e["status"],
                    "registered_at": e["registered_at"], "code_version": e["code_version"],
                    "result": e.get("result"), "card": model_card(e),
                    "features": [{"feature": FEATURES.get(k, k), "mean": v.get("mean"), "median": v.get("median"),
                                  "n": v.get("n")} for k, v in e.get("feature_profile", {}).items()]})
    return out


def _active(state_dir: Path, a: dict | None) -> dict | None:
    if not a:
        return None
    g = a.get("guardrail") or {}
    return {"experiment_id": a.get("experiment_id"), "category": a.get("category"), "t0": a.get("t0_c1"),
            "evaluate_on": a.get("c2_end") or a.get("c1_end"),
            "guardrail": {"checked": bool(g), "as_of": g.get("as_of"), "since": a.get("t0_c1"),
                          "metrics": g.get("metrics", {}),
                          "blocked_stores": a.get("blocked_stores", []), "suspend": g.get("suspend", []),
                          "unmonitored": g.get("unmonitored", [])},
            "exposure": {k: v for k, v in (a.get("exposure") or {}).items() if k not in ("failed_vouchers", "summary")}
            or None,
            "fairness": a.get("fairness"),
            "fairness_table": _fairness_table(state_dir, a.get("plan_dir"))}


def _guard(p: dict) -> dict:
    g = p.get("guardrail") or {}
    return {"checked": bool(g), "as_of": g.get("as_of"), "since": p.get("current_rollout"),
            "metrics": g.get("metrics", {}), "blocked_stores": p.get("blocked_stores", []),
            "suspend": g.get("suspend", []), "unmonitored": g.get("unmonitored", [])}


def _production(state_dir: Path, items: list) -> list:
    out = []
    for p in items:
        runs = p.get("rollout_runs") or []
        out.append({"category": p.get("category"), "experiment_id": p.get("experiment_id"), "since": p.get("since"),
                    "rollouts": len(runs), "holdout": p.get("holdout_results", []), "drift": p.get("drift"),
                    "fairness": p.get("fairness"), "guardrail": _guard(p),
                    "fairness_table": _fairness_table(state_dir, runs[-1] if runs else None)})
    return out


def ops_runs(state_dir: Path, limit: int = 10) -> list:
    f = state_dir.parent / "ops" / "runs.jsonl"
    if not f.exists():
        return []
    rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()][-limit:]
    return [{"as_of": r.get("as_of"), "ok": r.get("ok"), "finished": r.get("finished"),
             "steps": [{k: s.get(k) for k in ("step", "status", "seconds", "error")} for s in r.get("steps", [])],
             "alerts": [a.get("title") for a in r.get("alerts", [])]} for r in reversed(rows)]


def assurance(state_dir: Path) -> dict:
    f = state_dir / "engine_state.json"
    if not f.exists():
        return {"available": False}
    state = json.loads(f.read_text(encoding="utf-8"))
    events = [h for h in state.get("history", []) if h.get("event") in EVENTS]
    return to_builtin({"available": True, "status": state.get("status"), "data": state.get("data"), "active": _active(state_dir, state.get("active")),
                       "production": _production(state_dir, state.get("production", [])),
                       "registry": _registry(state), "portfolio": state.get("portfolio"), "fairness_benefit": state.get("fairness_benefit"), "contact": state.get("contact"), "ops": ops_runs(state_dir), "events": events[-60:][::-1]})


def _engine_backtest(state_dir: Path) -> Path | None:
    f = state_dir / "engine_state.json"
    if not f.exists():
        return None
    d = _run_dir(state_dir, (json.loads(f.read_text(encoding="utf-8")).get("bia") or {}).get("run"))
    return d / RESULT_FILE if d and (d / RESULT_FILE).exists() else None


def bia_backtest(state_dir: Path) -> dict:
    found = []
    for f, source in ((_engine_backtest(state_dir), "mesin"), (state_dir.parent / "backtest" / RESULT_FILE, "manual")):
        if f and f.exists():
            found.append(json.loads(f.read_text(encoding="utf-8")) | {"source": source})
    if not found:
        return {"available": False, "reason": "backtest belum dijalankan"}
    return max(found, key=lambda r: (bool(r.get("available")), r.get("as_of") or "", r["source"] == "mesin"))
