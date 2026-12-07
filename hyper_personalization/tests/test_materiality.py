import copy
import json
from pathlib import Path

import numpy as np
import pytest

from hp.application.decision_engine import DecisionEngine
from hp.application.sim_world import narrative
from hp.domain.experiment import materiality
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}
SECRET = b"materiality-test"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _big(df):
    df = df.copy()
    df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
    return df


def test_projection_scales_per_member_effect_to_a_year():
    p = materiality.project({"est": 1000.0, "ci": [400.0, 1600.0]}, 200, 14, 0.1)
    k = 200 * 0.9 * 365 / 14
    assert p["conservative_rp"] == pytest.approx(400 * k) and p["estimate_rp"] == pytest.approx(1000 * k)
    assert materiality.apply("SCALE_UP_CONTROLLED", p, 400 * k + 1) == materiality.CODE
    assert materiality.apply("SCALE_UP_CONTROLLED", p, 400 * k - 1) == "SCALE_UP_CONTROLLED"
    assert materiality.apply("SCALE_UP_CONTROLLED", p, None) == "SCALE_UP_CONTROLLED"
    assert materiality.apply("STOP_NEGLIGIBLE", p, 1e18) == "STOP_NEGLIGIBLE"


def _run(world, tmp_path, limit):
    ds, lines, info = world
    gov = {**GOV, "materiality": {"min_annual_net_rp": limit}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), gov, SECRET)
    assert eng.step(ds, lines, info, "2026-04-06", _big)["action"] == "LAUNCH"
    a = eng.state["active"]
    r = eng.step(ds, lines, info, a["c1_end"], _big)
    return eng, a, r


def test_proven_but_small_program_is_not_scaled(world, tmp_path):
    eng, a, r = _run(world, tmp_path, 1e15)
    assert r["decision"] == materiality.CODE
    assert eng.state["excluded"][a["category"]] == "ALL" and not eng.state["production"]
    proj = [h for h in eng.state["history"] if h["event"] == "PROJECTION"]
    assert len(proj) == 1 and proj[0]["conservative_rp"] > 0
    assert "Proyeksi uang" in Path(r["dir"], "data_science__evaluation_report.md").read_text(encoding="utf-8")
    assert narrative.text(proj[0])[0].startswith("Proyeksi 12 bulan")


def test_without_limit_projection_is_reported_and_scale_up_stands(world, tmp_path):
    eng, a, r = _run(world, tmp_path, None)
    assert r["decision"] == "SCALE_UP_CONTROLLED" and eng.state["production"]
    assert any(h["event"] == "PROJECTION" for h in eng.state["history"])
