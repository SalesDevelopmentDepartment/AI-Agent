from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from hp.application.sim_world import engine_detail, journeys, measured, narrative
from hp.domain.simulation import ledger
from hp.domain.simulation.truth import PROGRAMS

LABEL = "SIMULASI"
WORLD_FILE = "sim_world.json"
MEMBERS_FILE = "members.json"
ROOT = "outputs/sim_world"
NAMES = {"PRM": "Promosi personal", "WBK": "Win-back", "CMP": "Produk baru", "DSC": "Product discovery",
         "BND": "Bundle", "RPL": "Pengingat beli ulang", "LOY": "Poin loyalty", "SUP": "Promo supplier"}


def _json(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _dates(truth: pd.DataFrame, ledger_rows: list[dict], as_of, every_days: int) -> list[pd.Timestamp]:
    if ledger_rows:
        out = sorted({pd.Timestamp(r["as_of"]) for r in ledger_rows})
    elif len(truth):
        start = pd.to_datetime(truth["valid_from"]).min().normalize()
        out = list(pd.date_range(start, pd.Timestamp(as_of), freq=f"{every_days}D"))
    else:
        out = []
    end = pd.Timestamp(as_of).normalize()
    return [d for d in out if d <= end] + ([end] if not out or out[-1] < end else [])


def strategies(proof_dir) -> dict | None:
    r = _json(Path(proof_dir) / "proof_result.json") if proof_dir else None
    if not r:
        return None
    out = {}
    for name, sc in (r.get("scenarios") or {}).items():
        agg = sc.get("aggregate") or {}
        out[name] = {"label": sc.get("label", name), "strategies": agg.get("strategies"),
                     "machine_beats_mass": agg.get("machine_beats_mass")}
    return {"data_through": r.get("data_through"), "starts": r.get("starts"), "seeds": r.get("seeds"),
            "scenarios": out}


def build(roots: dict[str, str], truth: pd.DataFrame, states: dict[str, dict], scenario: str, scenario_cfg: dict,
          as_of, secret: bytes, ledger_rows: list[dict] | None = None, calibration: dict | None = None,
          proof_dir=None, every_days: int = 7, projection: dict | None = None) -> tuple[dict, list[dict]]:
    dates = _dates(truth, ledger_rows or [], as_of, every_days)
    timeline = ledger.series(truth, dates)
    assign = pd.concat([measured.assignments(r) for r in roots.values()], ignore_index=True)
    codes = sorted({PROGRAMS.get(p, p) for p in roots})
    world = {
        "label": LABEL, "scenario": scenario, "scenario_label": scenario_cfg.get("label", scenario),
        "as_of": str(pd.Timestamp(as_of).date()), "generated_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
        "programs": [{"code": c, "name": NAMES.get(c, c)} for c in codes],
        "assumptions": {k: v for k, v in scenario_cfg.items() if k != "label"},
        "calibration": {"as_of": (calibration or {}).get("as_of"), "pooled_slope": (calibration or {}).get("pooled_slope"),
                        "categories": len((calibration or {}).get("categories") or {})},
        "status": {PROGRAMS.get(p, p): (st or {}).get("status") for p, st in states.items()},
        "projection": projection,
        "timeline": timeline, "events": narrative.events(states),
        "measured": measured.compare(truth, roots, states), "comparison": strategies(proof_dir),
        "engines": engine_detail.build(roots, states),
    }
    return world, journeys.build(truth, assign, as_of, secret)


def write(out_dir, world: dict, members: list[dict]) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / WORLD_FILE).write_text(json.dumps(world, ensure_ascii=False, default=str), encoding="utf-8")
    (out / MEMBERS_FILE).write_text(json.dumps({"label": LABEL, "members": members}, ensure_ascii=False, default=str),
                                    encoding="utf-8")
    return out


def scenarios(root=ROOT) -> list[str]:
    return sorted(p.parent.name for p in Path(root).glob(f"*/{WORLD_FILE}"))


def load(scenario: str, root=ROOT) -> dict | None:
    return _json(Path(root) / scenario / WORLD_FILE)


def load_members(scenario: str, root=ROOT) -> dict | None:
    return _json(Path(root) / scenario / MEMBERS_FILE)
