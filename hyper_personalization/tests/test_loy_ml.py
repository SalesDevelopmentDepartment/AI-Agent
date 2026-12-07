import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application.dataset_service import build_targeting
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import loy_ml
from hp.domain.ml import drift_risk, uplift_model
from hp.domain.sales.transactions import prepare_lines
from hp.domain.targeting import loyalty_sku
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
LOY = json.loads((ROOT / "config/loyalty_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
R = loy_ml.rules(GOV, LOY)
T0 = "2026-06-01"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _cfg(pct=3):
    cfg = copy.deepcopy(LOY)
    cfg["offer"].update({"discount_pct": pct, "redemption_share": 0.7})
    cfg["eligibility"]["min_margin_after_discount"] = 0.05
    return cfg


def _ml(ctx, ds, lines, **rules):
    if rules:
        ctx.gov = {**ctx.gov, "loy_ml": {**GOV["loy_ml"], **rules}}
    return loy_ml.attach(ctx, ds, lines, pd.Timestamp(T0))


def test_drift_risk_model_is_validated_out_of_time(world):
    _, lines, _ = world
    df = drift_risk.training(lines, T0, R)
    assert df["origin"].nunique() == 3 and 0 < df["y"].mean() < 1
    v = drift_risk.validate(df)
    assert v["ok"] and v["auc"] > 0.6 and v["brier"] < v["brier_base"]


def test_rule_mode_gives_points_on_favorite_sku_near_its_due_date(world):
    ds, lines, _ = world
    scored, _ = build_targeting(ds, lines, _cfg(), T0, b"loy")
    e = scored[scored["eligible"]]
    assert len(e) and e["sku"].notna().all() and e["overdue_ratio"].between(*loyalty_sku.RULE_WINDOW).all()
    assert loyalty_sku.NOT_NEAR_DUE in set(scored["ineligible_reason"])


def test_phase1_keeps_only_sure_buyers_who_are_drifting(world, tmp_path):
    ds, lines, _ = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(LOY), GOV, b"loy")
    d = _ml(eng.ctx, ds, lines, risk_ratio=0.3)
    ml = d["loy_ml"]
    assert ml["phase"] == 1 and ml["propensity"]["usable"] and ml["risk"]["usable"]
    assert ml["risk_cut"] == pytest.approx(0.3 * ml["risk_base_rate"])
    scored, _ = build_targeting(d, lines, _cfg(), T0, b"loy")
    reasons = set(scored["ineligible_reason"])
    assert {loyalty_sku.NEEDS_DISCOUNT, loyalty_sku.STABLE} <= reasons
    e = scored[scored["eligible"]]
    assert len(e) and (e["p_buy"] > R["p_sure"]).all() and (e["drift_risk"] >= ml["risk_cut"] - 1e-12).all()


def test_stricter_risk_cut_never_adds_members(world, tmp_path):
    ds, lines, _ = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(LOY), GOV, b"loy")
    loose, _ = build_targeting(_ml(eng.ctx, ds, lines, risk_ratio=0.3), lines, _cfg(), T0, b"loy")
    strict, _ = build_targeting(_ml(eng.ctx, ds, lines, risk_ratio=1.0), lines, _cfg(), T0, b"loy")
    assert set(strict.loc[strict["eligible"], "account_id"]) <= set(loose.loc[loose["eligible"], "account_id"])


def test_points_level_respects_margin_after_redeemed_share(world):
    ds, lines, _ = world
    cfg = _cfg(5)
    cfg["eligibility"]["min_margin_after_discount"] = 0.2
    full = loyalty_sku.margin_rules(cfg, 1.0)["discount_pct"]
    part = loyalty_sku.margin_rules(cfg, 0.7)["discount_pct"]
    assert full == 5 and part == pytest.approx(3.5)
    a, _ = build_targeting(ds, lines, {**cfg, "offer": {**cfg["offer"], "redemption_share": 1.0}}, T0, b"loy")
    b, _ = build_targeting(ds, lines, cfg, T0, b"loy")
    assert b["eligible"].sum() >= a["eligible"].sum()


def test_launch_sends_points_for_one_favorite_sku(world, tmp_path):
    ds, lines, info = world
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False, "loy_ml": {"enabled": False}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(LOY), gov, b"loy")
    r = eng.step(ds, lines, info, T0)
    assert r["action"] == "LAUNCH", r
    a = eng.state["active"]
    assert a["category"] == loyalty_sku.CATEGORY and a["post_days"] + a["cfg"]["windows"]["treatment_days"] == 90
    pay = pd.read_csv(Path(a["plan_dir"]) / "app_team__offer_payload_RESTRICTED.csv")
    main = pay[pay["arm"] == "utama"]
    assert len(main) and (main["benefit"] == "points").all() and main["sku"].notna().all()
    text = (Path(a["plan_dir"]) / "management__summary.md").read_text(encoding="utf-8")
    assert "SKU favorit" in text and a["face_value_max"] > 0


def test_phase_two_and_three_follow_completed_points_tests(world, tmp_path, monkeypatch):
    ds, lines, _ = world
    monkeypatch.setattr(uplift_model, "validate", lambda df, fold, m, cols=None: {
        "ok": True, "top_half_effect": 1.0, "bottom_half_effect": 0.0, "overall_effect": 0.5,
        "n_treated": int((df["z"] == 1).sum()), "n_control": int((df["z"] == 0).sum())})
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(LOY), GOV, b"loy")
    monkeypatch.setattr(loy_ml, "uplift_frame", lambda ctx, lines, done, r: pd.DataFrame(
        {**{c: [1.0, 2.0, 3.0, 4.0] for c in drift_risk.FEATURES}, "z": [1, 0, 1, 0], "net": [5.0, 1.0, 6.0, 2.0]}))
    base = {"category": loyalty_sku.CATEGORY, "result": {"decision": "STOP_NEGLIGIBLE", "est": 100.0,
                                                          "ci": [-50.0, 250.0]}, "learning": {"outcomes_run": "x"}}
    eng.state["registry"] = [{**base, "experiment_id": "L1", "ml_phase": 1}]
    eng.state["excluded"][loyalty_sku.CATEGORY] = "ALL"
    ml = _ml(eng.ctx, ds, lines)["loy_ml"]
    assert ml["phase"] == 2 and loyalty_sku.CATEGORY not in loy_ml.excluded(eng.ctx, ml)
    eng.state["registry"].append({**base, "experiment_id": "L2", "ml_phase": 2,
                                  "learning": {"outcomes_run": "x", "discount_pct": 3}})
    ml = _ml(eng.ctx, ds, lines)["loy_ml"]
    assert ml["phase"] == 3 and set(ml["discount_shares"]) == {"diskon_3", "diskon_5"}
    plan = {"cfg": {"offer": {"discount_pct": 3}}, "face_value_max": 300.0}
    mp = loy_ml.on_launch(eng.ctx, {"loy_ml": ml}, pd.DataFrame({"account_id": [f"A{i}" for i in range(400)]}), plan, "E")
    assert set(mp["discount_pct"]) == {3, 5} and plan["face_value_max"] == 500.0
