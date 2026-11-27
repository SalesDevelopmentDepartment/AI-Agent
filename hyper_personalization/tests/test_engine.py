import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application.decision_engine import DecisionEngine
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
SECRET = b"engine-test"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _big_effect(df):
    df = df.copy()
    df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
    return df


def test_engine_full_cycle_without_human_parameters(world, tmp_path):
    ds, lines, info = world
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), gov, SECRET)
    r = eng.step(ds, lines, info, "2026-04-06", _big_effect)
    assert r["action"] == "LAUNCH"
    a = eng.state["active"]
    for k in ("hurdle_per_account", "target_ci_halfwidth", "min_effect_of_interest", "winsor_cap"):
        assert a["cfg"]["analysis"][k] is not None
    assert a["cfg"]["design"]["selected"] is not None
    plan_dir = Path(a["plan_dir"])
    for f in ("app_team__offer_payload_RESTRICTED.csv", "store_ops__stock_plan.csv", "finance__exposure.json",
              "management__summary.md", "experiment_assignment.csv"):
        assert (plan_dir / f).exists()
    assert "account_id" not in pd.read_csv(plan_dir / "experiment_assignment.csv").columns

    assert eng.step(ds, lines, info, "2026-04-13", _big_effect)["action"] == "WAIT"
    r = eng.step(ds, lines, info, a["c1_end"], _big_effect)
    assert r["action"] == "DECISION" and r["decision"] == "SCALE_UP_CONTROLLED"
    assert eng.state["status"] == "IDLE"
    assert eng.state["excluded"][a["category"]] == "ALL"
    assert eng.state["production"] and (tmp_path / "engine_state.json").exists()

    eng2 = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), gov, SECRET)
    assert eng2.state["cycle"] == 1


def test_engine_no_go_on_data_gate(world, tmp_path):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), {**GOV, "min_identity_coverage_sales": 0.99}, SECRET)
    r = eng.step(ds, lines, info, "2026-04-06")
    assert r["action"] == "NO_GO" and eng.state["status"] == "IDLE"
    assert eng.step(ds, lines, info, "2026-04-13")["action"] == "WAIT"


def test_engine_postpones_ramadan(world, tmp_path):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), {**GOV, "min_plausible_effect_to_mde": 0.0}, SECRET)
    r = eng.step(ds, lines, info, "2026-02-01")
    assert r["action"] == "POSTPONE" and pd.Timestamp(r["next_check"]) > pd.Timestamp("2026-03-19")
