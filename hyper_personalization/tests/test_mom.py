import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import mom_service, ppi_service
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import mom_status
from hp.domain.mission import basket
from hp.domain.ml import return_propensity as rp
from hp.domain.preference import ppi
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
CMP = json.loads((ROOT / "config/complement_config.json").read_text(encoding="utf-8"))
T0 = "2026-04-06"
R = mom_service.rules(GOV)


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_trips_are_grouped_into_named_missions(world):
    _, lines, _ = world
    s = mom_service.summary(lines, T0, R)
    assert s["available"] and R["k_min"] <= s["k"] <= R["k_max"]
    names = [m["mission"] for m in s["missions"]]
    assert basket.QUICK in names and basket.STOCK in names and len(set(names)) == len(names)
    assert sum(m["share"] for m in s["missions"]) == pytest.approx(1.0)
    quick = next(m for m in s["missions"] if m["mission"] == basket.QUICK)
    stock = next(m for m in s["missions"] if m["mission"] == basket.STOCK)
    assert quick["spend_median"] < stock["spend_median"]
    md = mom_service.summary_lines(s)
    assert "## Misi belanja (MOM)" in md and any(basket.QUICK in x for x in md)


def test_member_features_and_sleep(world):
    _, lines, _ = world
    f = mom_service.frame(lines, T0, R)
    assert list(f.columns) == basket.COLS and f.notna().all().all() and len(f) > 1000
    assert f["mom_quick_share"].between(0, 1).all() and f["mom_weekend_share"].between(0, 1).all()
    assert mom_service.frame(lines, T0, {**R, "min_trips": 10 ** 9}) is None
    assert not mom_service.summary(lines, T0, {**R, "min_trips": 10 ** 9})["available"]
    assert mom_service.frame(lines, T0, {**R, "enabled": False}) is None


def test_labels_are_stable_for_the_same_data(world):
    _, lines, _ = world
    t = basket.trips(lines, T0, 180)
    a, b = basket.fit(t, R), basket.fit(t, R)
    assert (a["labels"] == b["labels"]).all()


def test_shared_frame_carries_mission_features(world):
    ds, lines, _ = world
    f = ppi_service.shared(lines, ds["products"], T0, ppi_service.rules(GOV))
    assert set(basket.COLS) <= set(f.columns)
    j = ppi.join(pd.DataFrame({"a": [1.0]}, index=pd.Index(["nobody"], name="account_id")), f)
    assert j.loc["nobody", "mom_weekend_share"] == basket.NEUTRAL["mom_weekend_share"]


def test_mom_features_pass_their_own_gate():
    rng = np.random.default_rng(6)
    n = 3000
    base, quick = rng.normal(size=n), rng.normal(size=n)
    df = pd.DataFrame({c: rng.normal(size=n) for c in rp.FEATURES + basket.COLS})
    df["interval_shrunk"], df["mom_quick_share"] = base, quick
    df["y"] = (rng.uniform(size=n) < 1 / (1 + np.exp(-(base + 2.0 * quick)))).astype(int)
    df["origin"] = np.arange(n) % 3
    m, v = ppi_service.fit_best(df, rp.FEATURES, rp.fit, rp.validate, {"min_auc": 0.5, "ppi": ppi_service.rules(GOV)})
    assert v["mom"]["used"] and "mom_quick_share" in m.hp_cols and ppi_service.uses(m)
    assert ppi_service.summary(v, "mom").startswith("fitur misi belanja (MOM) dipakai")


def test_status_report(world, tmp_path):
    _, lines, _ = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), CMP, GOV, b"np-test")
    mom_status.record(eng.ctx, lines, T0)
    assert eng.ctx.state["mom"]["summary"]["available"]
    a = {"ml": {"propensity": {"mom": {"available": True, "used": False, "auc_without": 0.7, "auc_with": 0.7}}}}
    md = mom_status.report(eng.ctx, a)
    assert "## Misi belanja (MOM)" in md and any("MOM) tidak dipakai" in x for x in md)
