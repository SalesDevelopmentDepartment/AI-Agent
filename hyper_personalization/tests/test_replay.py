import copy
import json
from pathlib import Path

import pandas as pd

from hp.application import replay_service
from hp.application.decision_engine import DecisionEngine
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}


def test_replay_with_injected_effect_reaches_production_without_future_data(tmp_path):
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    seen = []

    class Spy(DecisionEngine):
        def step(self, ds, lines, info, as_of, outcome_transform=None):
            seen.append((pd.Timestamp(as_of), lines["date"].max()))
            return super().step(ds, lines, info, as_of, outcome_transform)

    eng = Spy(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, b"replay")
    steps = []
    r = replay_service.replay(eng, ds, lines, info, "2026-04-06", "2026-07-06", every_days=7, inject_rp=300000.0,
                              on_step=lambda *a: steps.append(a[3]["action"]))
    assert all(last < day for day, last in seen) and len(seen) == 14
    assert r["production"] and r["production"][0]["rollouts"] >= 1 and r["events"]["PRODUCTION_ROLLOUT"] >= 1
    assert "LAUNCH" in steps and "WAIT" not in steps and r["contact"]["breaches"] == 0
    text = replay_service.report(r)
    assert "Simulasi" in text and "Produksi" in text


def test_injected_effect_only_touches_targeted_treatment():
    df = pd.DataFrame({"y": [0.0] * 4, "z_offer": [1, 1, 0, 0], "s_flag": [1, 0, 1, 0]})
    out = replay_service.injected_effect(100.0)(df)
    assert out["y"].tolist() == [100.0, 0.0, 0.0, 0.0] and df["y"].sum() == 0
