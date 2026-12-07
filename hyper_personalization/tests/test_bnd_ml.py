import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application.dataset_service import CHAMPION_SLICE, build_targeting
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import bnd_ml
from hp.domain.bundle import policy as bundle
from hp.domain.ml import bundle_propensity, bundle_targeting, uplift_model
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BND = json.loads((ROOT / "config/bundle_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False, "max_candidate_categories": 4,
         "bundle": {**GOV["bundle"], "min_lift": 0.0, "max_pairs": 2}}
T0 = "2026-06-01"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _eng(tmp_path, **ml):
    gov = {**LOOSE, "bnd_ml": {**GOV["bnd_ml"], **ml}}
    return DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BND), gov, b"bnd")


def _cfg(ml: dict) -> dict:
    a, c = next(iter(ml["pairs"])).split("|")
    cfg = copy.deepcopy(BND)
    cfg["offer"].update({"category": c, "discount_pct": 10})
    cfg["bundle"]["anchor"] = a
    return cfg


def test_together_label_needs_both_categories_in_one_basket():
    rows = [("a", "T1", "ROTI"), ("a", "T1", "SELAI"), ("b", "T2", "ROTI"), ("b", "T3", "SELAI")]
    lines = pd.DataFrame([{"account_id": a, "txn_id": t, "category": c, "qty": 1.0, "ts": pd.Timestamp("2026-05-03")}
                          for a, t, c in rows])
    y = bundle_propensity.bought_together(lines, ["a", "b", "c"], "2026-05-01", 14, "ROTI", "SELAI")
    assert y.to_dict() == {"a": 1, "b": 0, "c": 0}


def test_pair_model_is_validated_out_of_time(world, tmp_path):
    ds, lines, _ = world
    ml = bnd_ml.attach(_eng(tmp_path).ctx, ds, lines, pd.Timestamp(T0))["bnd_ml"]
    assert ml["phase"] == 1 and len(ml["pairs"]) == 2
    v = next(iter(ml["pairs"].values()))["validation"]
    assert v["usable"] and v["auc"] > 0.6 and v["brier"] < v["brier_base"] and v["rows_app"] > 0


def test_phase1_keeps_only_members_in_the_uncertain_zone(world, tmp_path):
    ds, lines, _ = world
    d = bnd_ml.attach(_eng(tmp_path, p_min=0.05, p_max=0.4).ctx, ds, lines, pd.Timestamp(T0))
    scored, _ = build_targeting(d, lines, _cfg(d["bnd_ml"]), T0, b"bnd")
    reasons = set(scored["ineligible_reason"])
    assert {bundle_targeting.TOGETHER_ANYWAY, bundle_targeting.TOGETHER_UNLIKELY} <= reasons
    assert bundle.ALREADY_TOGETHER not in reasons
    e = scored[scored["eligible"]]
    assert len(e) and e["p_together"].between(0.05, 0.4).all()


def test_unusable_pair_model_falls_back_to_rules(world, tmp_path):
    ds, lines, _ = world
    d = bnd_ml.attach(_eng(tmp_path, min_auc=0.999).ctx, ds, lines, pd.Timestamp(T0))
    assert d["bnd_ml"]["phase"] == 0
    cfg = _cfg(d["bnd_ml"])
    assert bnd_ml.summary(d["bnd_ml"], cfg)["phase"] == 0
    a, _ = build_targeting(d, lines, cfg, T0, b"bnd")
    b, _ = build_targeting(ds, lines, cfg, T0, b"bnd")
    assert a["eligible"].sum() == b["eligible"].sum() and "p_together" not in a


def test_launch_records_anchor_and_reports_pair_model(world, tmp_path):
    ds, lines, info = world
    eng = _eng(tmp_path, p_min=0.05, p_max=0.4)
    r = eng.step(ds, lines, info, T0)
    assert r["action"] == "LAUNCH", r
    a = eng.state["active"]
    entry = eng.state["registry"][-1]
    assert entry["anchor"] == a["cfg"]["bundle"]["anchor"] and entry["ml_phase"] == 1
    assert a["ml"]["phase"] == 1 and a["ml"]["pair"] == f"{entry['anchor']}|{a['category']}"
    md = bnd_ml.report(eng.ctx, pd.DataFrame(), {**a, "ml": dict(a["ml"])}, None, 2)
    assert "## Machine learning BND" in md and any("peluang beli bersama" in x for x in md)


def test_phase_two_and_three_follow_completed_bundle_tests(world, tmp_path, monkeypatch):
    ds, lines, _ = world
    monkeypatch.setattr(uplift_model, "validate", lambda df, fold, m, cols=None: {
        "ok": True, "top_half_effect": 1.0, "bottom_half_effect": 0.0, "overall_effect": 0.5,
        "n_treated": int((df["z"] == 1).sum()), "n_control": int((df["z"] == 0).sum())})
    monkeypatch.setattr(bnd_ml, "uplift_frame", lambda ctx, lines, done, r: pd.DataFrame(
        {**{c: [1.0, 2.0, 3.0, 4.0] for c in bundle_propensity.FEATURES}, "z": [1, 0, 1, 0], "net": [5.0, 1.0, 6.0, 2.0]}))
    eng = _eng(tmp_path)
    base = {"category": "X", "anchor": "A", "result": {"decision": "STOP_NEGLIGIBLE", "est": 100.0, "ci": [-50.0, 250.0]},
            "learning": {"outcomes_run": "x"}}
    eng.state["registry"] = [{**base, "experiment_id": "B1", "ml_phase": 1}]
    eng.state["excluded"]["X"] = "ALL"
    ml = bnd_ml.attach(eng.ctx, ds, lines, pd.Timestamp(T0))["bnd_ml"]
    assert ml["phase"] == 2 and "X" not in bnd_ml.excluded(eng.ctx, ml)
    eng.state["registry"].append({**base, "experiment_id": "B2", "ml_phase": 2,
                                  "learning": {"outcomes_run": "x", "discount_pct": 10}})
    ml = bnd_ml.attach(eng.ctx, ds, lines, pd.Timestamp(T0))["bnd_ml"]
    assert ml["phase"] == 3 and set(ml["discount_shares"]) == {"diskon_5", "diskon_10", "diskon_15"}
    plan = {"cfg": {"offer": {"discount_pct": 10}}, "face_value_max": 1000.0}
    mp = bnd_ml.on_launch(eng.ctx, {"bnd_ml": ml}, pd.DataFrame({"account_id": [f"A{i}" for i in range(400)]}), plan, "E")
    assert set(mp["discount_pct"]) == {5, 10, 15} and plan["face_value_max"] == 1500.0


def test_challenger_slice_only_touches_the_champion_pair(world, tmp_path):
    ds, lines, _ = world
    eng = _eng(tmp_path)
    d = bnd_ml.attach(eng.ctx, ds, lines, pd.Timestamp(T0))
    cfg = _cfg(d["bnd_ml"])
    eng.state["production"] = [{"category": cfg["offer"]["category"], "experiment_id": "P1", "cfg": cfg}]
    d = bnd_ml.attach(eng.ctx, ds, lines, pd.Timestamp(T0))
    assert d["bnd_slice"] == {"share": 0.2, "keep": "challenger", "cats": [cfg["offer"]["category"]]}
    got, _ = build_targeting(d, lines, cfg, T0, b"bnd")
    assert CHAMPION_SLICE in set(got["ineligible_reason"])
    other = copy.deepcopy(cfg)
    a, c = next(k for k in d["bnd_ml"]["pairs"] if not k.endswith("|" + cfg["offer"]["category"])).split("|")
    other["offer"]["category"], other["bundle"]["anchor"] = c, a
    free, _ = build_targeting(d, lines, other, T0, b"bnd")
    assert CHAMPION_SLICE not in set(free["ineligible_reason"])
    assert bnd_ml.slice_for(eng.ctx, "production", 0.2) is None
