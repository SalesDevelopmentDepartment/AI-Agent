from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from hp.application.explain_service import to_builtin

RESTRICTED_MARK = "RESTRICTED"


def engine_overview(state_dir: Path) -> dict:
    state_file = state_dir / "engine_state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else None
    runs = []
    if state_dir.exists():
        for d in sorted((p for p in state_dir.iterdir() if p.is_dir()), reverse=True):
            runs.append({"name": d.name, "files": sorted(f.name for f in d.iterdir() if f.is_file())})
    summary = None
    if state:
        summary = {"status": state.get("status"), "cycle": state.get("cycle"), "excluded": state.get("excluded"),
                   "production": [{"category": p.get("category"), "since": p.get("since")} for p in state.get("production", [])],
                   "active": {k: (state.get("active") or {}).get(k) for k in
                              ("experiment_id", "category", "t0_c1", "c1_end", "t0_c2", "c2_end", "rationale")}
                   if state.get("active") else None,
                   "history": state.get("history", [])}
    return {"state_dir": str(state_dir), "state": summary, "runs": runs}


def run_detail(state_dir: Path, name: str) -> dict:
    d = (state_dir / name).resolve()
    if d.parent != state_dir.resolve() or not d.is_dir():
        raise FileNotFoundError(name)
    out = {"name": name, "files": []}
    for f in sorted(d.iterdir()):
        item = {"name": f.name, "restricted": RESTRICTED_MARK in f.name}
        if f.suffix == ".csv":
            df = pd.read_csv(f)
            item["rows"] = len(df)
            if not item["restricted"] and f.name != "experiment_assignment.csv" and f.name != "global_holdout_log.csv":
                item["preview"] = to_builtin(df.head(60))
            if f.name in ("experiment_assignment.csv", "global_holdout_log.csv"):
                keys = [c for c in ("cohort", "arm", "s_flag", "holdout") if c in df.columns]
                if keys:
                    agg = df.groupby(keys).size().reset_index(name="accounts")
                    if "z_offer" in df.columns:
                        agg["offers"] = df.groupby(keys)["z_offer"].sum().to_numpy()
                    item["aggregate"] = to_builtin(agg)
        elif f.suffix == ".json":
            item["content"] = json.loads(f.read_text(encoding="utf-8"))
        elif f.suffix == ".md":
            item["content"] = f.read_text(encoding="utf-8")
        out["files"].append(item)
    return to_builtin(out)
