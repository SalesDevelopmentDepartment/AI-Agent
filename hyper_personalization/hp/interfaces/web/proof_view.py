from __future__ import annotations

import json
from pathlib import Path

from hp.infrastructure.simulation import files

PROOF_FILE = "proof_result.json"
REPORT_FILE = "management__bukti_simulasi.md"
STATE_FILE = "engine_state.json"
DECISION_PREFIXES = ("LAUNCH", "DECISION", "INTERIM", "PRODUCTION", "STOP", "NO_GO", "SUSPEND")
SAFE_KEYS = ("date", "event", "experiment_id", "category", "decision", "stage", "reason", "recipients")


def _json(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _event(h: dict) -> dict:
    return {k: h[k] for k in SAFE_KEYS if k in h and isinstance(h[k], (str, int, float, bool))}


def proof(proof_dir: Path) -> dict:
    res = _json(proof_dir / PROOF_FILE)
    if res is None:
        return {"available": False, "dir": str(proof_dir)}
    report = proof_dir / REPORT_FILE
    return {"available": True, "result": res, "report": report.read_text(encoding="utf-8") if report.exists() else None,
            "updated": (proof_dir / PROOF_FILE).stat().st_mtime}


def _program(state: dict, code: str) -> dict:
    a = state.get("active") or {}
    return {"code": code, "status": state.get("status"), "last_step": state.get("last_step"),
            "active": {k: a.get(k) for k in ("experiment_id", "category", "t0_c1", "c1_end", "t0_c2", "c2_end")}
            if a else None,
            "production": [{"experiment_id": p.get("experiment_id"), "category": p.get("category"),
                            "since": p.get("since")} for p in state.get("production", [])],
            "events": [_event(h) | {"program": code} for h in state.get("history", [])
                       if str(h.get("event", "")).startswith(DECISION_PREFIXES)]}


def daily(sim_state: Path, winback_state: Path | None = None, extra: dict | None = None) -> dict:
    rows = files.load_ledger(sim_state)
    state = _json(sim_state / STATE_FILE)
    marked = (sim_state / files.MARKER_FILE).exists()
    if not rows and state is None:
        return {"available": False, "dir": str(sim_state)}
    out = {"available": True, "marked": marked, "rows": rows, "status": None, "active": None, "production": [],
           "events": [], "calibration": None, "programs": []}
    wb = _json(winback_state / STATE_FILE) if winback_state is not None else None
    states = [(state, "PRM"), (wb, "WBK")] + [(_json(Path(d) / STATE_FILE), code) for code, d in (extra or {}).items()]
    programs = [_program(st, code) for st, code in states if st]
    if programs:
        first = programs[0]
        out |= {k: first[k] for k in ("status", "last_step", "active", "production")}
        out["programs"] = [{k: v for k, v in p.items() if k != "events"} for p in programs]
        out["events"] = sorted((e for p in programs for e in p["events"]), key=lambda e: e.get("date", ""))[-40:]
    cal = files.load_calibration(sim_state)
    if cal:
        out["calibration"] = {"as_of": cal.get("as_of"), "pooled_slope": cal.get("pooled_slope"),
                              "pooled_cells": cal.get("pooled_cells")}
    return out


def view(proof_dir: Path, sim_state: Path, winback_state: Path | None = None, extra: dict | None = None) -> dict:
    return {"proof": proof(proof_dir), "daily": daily(sim_state, winback_state, extra)}
