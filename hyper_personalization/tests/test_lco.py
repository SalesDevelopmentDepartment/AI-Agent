import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import lco_service, learning_service, ppi_service
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import lco_status
from hp.domain.lifecycle import stage
from hp.domain.ml import return_propensity as rp
from hp.domain.preference import ppi
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
CMP = json.loads((ROOT / "config/complement_config.json").read_text(encoding="utf-8"))
T0 = "2026-04-06"
L = lco_service.rules(GOV)
SECRET = b"test-secret"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_classify_follows_the_stage_rules():
    idx = pd.Index(list("abcde"))
    s = lambda v: pd.Series(v, index=idx, dtype=float)
    got = stage.classify(tenure=s([400, 30, 400, 400, 400]), recency=s([200, 5, 20, 5, 5]),
                         overdue=s([5.0, 0.5, 2.0, 0.5, 0.5]), s1=s([0, 100, 100, 300, 100]),
                         s0=s([100, 0, 100, 100, 100]), v1=s([0, 2, 3, 6, 3]), r=stage.DEFAULTS)
    assert got.tolist() == [stage.LAPSED, stage.NEW, stage.DECLINING, stage.GROWING, stage.MATURE]


def test_profile_gives_every_member_a_stage_and_features(world):
    _, lines, _ = world
    p = lco_service.profile(lines, T0, L)
    assert set(p["stage"]) <= set(stage.ORDER) and len(set(p["stage"])) >= 3
    assert p[stage.COLS].notna().all().all() and (p["lc_stage"] == p["stage"].map(stage.CODE)).all()
    s = lco_service.summary(lines, T0, L)
    assert s["available"] and sum(s["distribution"].values()) == len(p)
    assert set(s["validity"]["return_rate"]) <= set(stage.ORDER)
    md = lco_service.summary_lines(s)
    assert "## Tahap pelanggan (LCO)" in md and any("pulih" in x for x in md)


def test_shared_frame_carries_lifecycle_features(world):
    ds, lines, _ = world
    f = ppi_service.shared(lines, ds["products"], T0, ppi_service.rules(GOV))
    assert set(stage.COLS) <= set(f.columns)
    j = ppi.join(pd.DataFrame({"a": [1.0]}, index=pd.Index(["nobody"], name="account_id")), f)
    assert j.loc["nobody", "lc_stage"] == stage.NEUTRAL["lc_stage"]
    assert lco_service.frame(lines, T0, {**L, "enabled": False}) is None


def test_lco_features_pass_their_own_gate():
    rng = np.random.default_rng(4)
    n = 3000
    base, trend = rng.normal(size=n), rng.normal(size=n)
    df = pd.DataFrame({c: rng.normal(size=n) for c in rp.FEATURES + ppi.BASE + stage.COLS})
    df["interval_shrunk"], df["lc_spend_trend"] = base, trend
    df["y"] = (rng.uniform(size=n) < 1 / (1 + np.exp(-(base + 2.0 * trend)))).astype(int)
    df["origin"] = np.arange(n) % 3
    m, v = ppi_service.fit_best(df, rp.FEATURES, rp.fit, rp.validate, {"min_auc": 0.5, "ppi": ppi_service.rules(GOV)})
    assert v["lco"]["used"] and "lc_spend_trend" in m.hp_cols


def _experiments(hetero: bool, n=6000, seed=3):
    rng = np.random.default_rng(seed)
    stg = rng.choice([stage.DECLINING, stage.GROWING], n)
    prog = rng.choice(["promotion", "complement"], n)
    z = rng.integers(0, 2, n)
    x = rng.gamma(2.0, 50000, n)
    good = ((prog == "promotion") & (stg == stage.DECLINING)) | ((prog == "complement") & (stg == stage.GROWING))
    lift = np.where(good, 25000.0, -5000.0) if hetero else np.full(n, 2000.0)
    y = 0.8 * x + rng.normal(0, 20000, n) + z * lift
    return pd.DataFrame({"account_pid": [f"p{i}" for i in range(n)], "z_offer": z, "x": x, "y": y, "k": z * 500.0,
                         "program": prog, "segment": rng.choice(["A", "B"], n), "stage": stg, "experiment_id": "E1",
                         "discount_pct": np.nan, "propensity": 0.5})


def test_stage_routing_wakes_only_when_stages_differ():
    gov = {"nba": {"weights": {"promotion": 0.5, "complement": 0.5}}}
    res = learning_service.learn(_experiments(True), gov, SECRET)
    rt = res["stage_routing"]
    assert rt["active"] and res["segmentation"] == "lifecycle"
    assert res["segment_weights"][stage.DECLINING]["promotion"] > 0.9
    assert learning_service.policy_payload(res, T0)["segmentation"] == "lifecycle"
    assert "Pengarahan mesin per tahap" in learning_service.report(res)
    flat = learning_service.learn(_experiments(False), gov, SECRET)
    assert not flat["stage_routing"]["active"] and flat["segmentation"] == "rfm"
    off = learning_service.learn(_experiments(True), {**gov, "lco": {"routing": {"enabled": False}}}, SECRET)
    assert not off["stage_routing"]["active"]


def test_effects_per_stage_in_evaluation():
    df = _experiments(True).assign(account_pid=lambda d: d["account_pid"])
    rows = lco_status.effects(df, df.set_index("account_pid")["stage"])
    got = {r["stage"]: r for r in rows}
    assert got[stage.DECLINING]["available"] and not got[stage.NEW]["available"]


def test_launch_records_stage_in_mapping(world, tmp_path):
    ds, lines, info = world
    cfg = copy.deepcopy(CMP)
    cfg["new_product"].update({"max_due_ratio": 99.0, "min_due_ratio": 0.0})
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "nba": {**GOV["nba"], "enabled": False}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), cfg, gov, b"np-test")
    r = eng.step(ds, lines, info, T0)
    assert r["action"] == "LAUNCH", r
    mp = pd.read_csv(Path(eng.state["active"]["plan_dir"]) / "id_mapping_RESTRICTED.csv", dtype=str)
    assert set(mp["lc_stage"]) <= set(stage.ORDER) | {"unknown"}
    assert eng.state["lco"]["summary"]["available"]
