import copy
import json
from pathlib import Path

import pandas as pd

from hp.application.decision_engine import DecisionEngine
from hp.application.sim_world import engine_detail
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))


def test_engine_detail_exposes_active_test_ml_candidates_and_history(tmp_path):
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), gov, b"detail")
    assert eng.step(ds, lines, info, "2025-04-07")["action"] == "LAUNCH"
    d = engine_detail.build({"promotion": str(tmp_path)}, {"promotion": eng.state})["PRM"]
    assert d["active"]["experiment_id"] and d["active"]["ml"]["phase"] in (0, 1)
    assert d["candidates"]["rows"] and {"status", "discount_pct"} <= set(d["candidates"]["rows"][0])
    assert d["experiments"][0]["ml_phase"] == 1 and d["experiments"][0]["decision"] is None
    json.dumps(d)
    a = eng.state["active"]
    d2 = pd.Timestamp(a["c1_end"])
    while eng.state.get("active") and d2 <= pd.Timestamp("2026-06-01"):
        eng.step(ds, lines, info, d2)
        d2 += pd.Timedelta(days=7)
    done = engine_detail.build({"promotion": str(tmp_path)}, {"promotion": eng.state})["PRM"]["experiments"][0]
    assert done["decision"] and "ml" in done["evaluation"]
