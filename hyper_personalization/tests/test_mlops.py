import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import mlops_service
from hp.application.dataset_service import build_targeting
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import model_registry
from hp.domain.mlops.drift import level, profile, psi
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.runtime.code_version import code_version, fingerprint
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}
SECRET = b"mlops-test"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _big(df):
    df = df.copy()
    df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
    return df


def test_psi_is_near_zero_for_same_distribution_and_high_for_shift():
    rng = np.random.default_rng(0)
    ref = profile(pd.Series(rng.normal(0, 1, 5000)))
    assert psi(ref, pd.Series(rng.normal(0, 1, 5000))) < 0.02
    assert psi(ref, pd.Series(rng.normal(1.5, 1, 5000))) > 0.25
    assert psi({"n": 0}, pd.Series([1.0])) is None


def test_level_thresholds():
    assert [level(v, 0.1, 0.25) for v in (0.05, 0.1, 0.3, None)] == ["stabil", "waspada", "alert", "tidak terukur"]


def test_drift_report_takes_worst_feature():
    rng = np.random.default_rng(1)
    base = pd.DataFrame({"score": rng.normal(0, 1, 3000), "affinity": rng.normal(0, 1, 3000)})
    ref = mlops_service.feature_profiles(base)
    now = base.assign(affinity=base["affinity"] + 2)
    r = mlops_service.drift_report(ref, now, {"psi_warning": 0.1, "psi_alert": 0.25})
    assert r["level"] == "alert" and r["features"]["score"]["level"] == "stabil" and len(r["alerts"]) == 1


def test_code_version_combines_commit_and_fingerprint():
    v = code_version()
    assert v.endswith("+" + fingerprint()) and len(fingerprint()) == 10


def test_launch_registers_policy_and_writes_model_card(world, tmp_path):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET, code_version="abc123+f00")
    assert eng.step(ds, lines, info, "2026-04-06")["action"] == "LAUNCH"
    entry = eng.state["registry"][0]
    assert entry["status"] == "eksperimen" and entry["code_version"] == "abc123+f00"
    assert entry["policy_version"] == eng.state["active"]["policy_version"]
    assert {"score", "affinity", "trips_365"} <= set(entry["feature_profile"])
    card = (Path(eng.state["active"]["plan_dir"]) / model_registry.CARD_FILE).read_text(encoding="utf-8")
    for section in ("## Tujuan dan keputusan", "## Data", "## Skor targeting", "## Desain uji", "## Hasil",
                    "## Versi dan persetujuan", "## Batasan", "## Rencana rollback"):
        assert section in card
    assert any(h["event"] == "POLICY_REGISTERED" for h in eng.state["history"])


def test_decision_updates_registry_and_card_then_production_checks_drift(world, tmp_path):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET)
    eng.step(ds, lines, info, "2026-04-06", _big)
    r = eng.step(ds, lines, info, eng.state["active"]["c1_end"], _big)
    assert r["decision"] == "SCALE_UP_CONTROLLED"
    entry = eng.state["registry"][0]
    assert entry["status"] == "produksi" and entry["result"]["est"] > 0
    assert "SCALE_UP_CONTROLLED" in (Path(r["dir"]) / model_registry.CARD_FILE).read_text(encoding="utf-8")
    p = eng.state["production"][0]
    assert p["drift"]["level"] in ("stabil", "waspada", "alert")
    assert (Path(p["rollout_runs"][0]) / "data_science__drift.json").exists()
    assert any(h["event"] == "DRIFT_CHECK" for h in eng.state["history"])


def test_shifted_population_raises_drift_alert(world, tmp_path):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET)
    eng.step(ds, lines, info, "2026-04-06", _big)
    eng.step(ds, lines, info, eng.state["active"]["c1_end"], _big)
    p = eng.state["production"][0]
    scored, _ = build_targeting(ds, lines, p["cfg"], "2026-06-01", SECRET)
    scored["score"] = scored["score"] * 10 + 1
    run = eng.storage.new_run(pd.Timestamp("2026-06-01"), "drift_check")
    out = model_registry.check_drift(eng.ctx, lines, pd.Timestamp("2026-06-01"), run, p, scored)
    assert out["level"] == "alert" and (Path(run) / "management__drift.md").exists()
    assert any(h["event"] == "DRIFT_ALERT" for h in eng.state["history"])
