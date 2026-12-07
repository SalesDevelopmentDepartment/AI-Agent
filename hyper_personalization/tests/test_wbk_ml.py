import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application.dataset_service import build_targeting
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import wbk_ml
from hp.domain.ml import return_propensity, return_timing, uplift_model, winback_targeting
from hp.domain.sales.transactions import prepare_lines
from hp.domain.winback import policy as winback
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
WB = json.loads((ROOT / "config/winback_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
R = wbk_ml.rules(GOV, WB)
T0 = "2026-06-01"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _cfg():
    cfg = copy.deepcopy(WB)
    cfg["offer"].update({"discount_pct": 10, "max_discount_rp": 50000, "voucher_share": 0.1})
    return cfg


class Curve:
    def __init__(self, drop_at):
        self.drop_at = drop_at

    def predict_proba(self, X):
        r = X[:, return_timing.FEATURES.index("overdue_ratio")]
        p = np.where(r < self.drop_at, 0.8, 0.2) if self.drop_at else np.full(len(r), 0.6)
        return np.column_stack([1 - p, p])


def test_return_model_learns_from_lapsed_history_and_is_validated_out_of_time(world):
    _, lines, _ = world
    df = return_propensity.training(lines, T0, R)
    assert set(return_propensity.FEATURES) <= set(df.columns) and df["origin"].nunique() == 3
    v = return_propensity.validate(df)
    assert v["ok"] and v["auc"] > 0.6 and v["brier"] < v["brier_base"]


def test_training_skips_members_who_received_an_offer(world):
    _, lines, _ = world
    df = return_propensity.training(lines, T0, R)
    hit = set(df.index[:50])
    cut = return_propensity.training(lines, T0, R, lambda since, until: hit)
    assert not hit & set(cut.index) and len(cut) < len(df)


def test_phase1_keeps_members_between_sure_return_and_lost(world, tmp_path):
    ds, lines, _ = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(WB), GOV, b"wbk")
    d = wbk_ml.attach(eng.ctx, ds, lines, pd.Timestamp(T0))
    ml = d["wbk_ml"]
    assert ml["phase"] == 1 and ml["propensity"]["usable"]
    scored, _ = build_targeting(d, lines, _cfg(), T0, b"wbk")
    reasons = set(scored["ineligible_reason"])
    assert {winback_targeting.WILL_RETURN, winback_targeting.UNLIKELY_RETURN} <= reasons
    e = scored[scored["eligible"]]
    assert len(e) and e["p_return"].between(R["p_min"], R["p_max"]).all()
    rule, _ = build_targeting(ds, lines, _cfg(), T0, b"wbk")
    assert set(e["account_id"]) <= set(rule.loc[rule["eligible"], "account_id"])


def test_non_app_members_add_training_rows_only(world, tmp_path):
    ds, lines, _ = world
    other = synthetic.generate(n_accounts=1500, seed=9)
    extra, _ = prepare_lines(other["lines"], other["products"])
    extra = extra.assign(account_id="X" + extra["account_id"].astype(str))
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(WB), GOV, b"wbk")
    d = wbk_ml.attach(eng.ctx, {**ds, "train_lines": extra}, lines, pd.Timestamp(T0))
    assert d["wbk_ml"]["propensity"]["rows_non_app"] > 0
    scored, _ = build_targeting(d, lines, _cfg(), T0, b"wbk")
    assert not scored["account_id"].astype(str).str.startswith("X").any()


@pytest.mark.parametrize("prev,share,n,awake", [
    (None, 0.12, 600, True), (None, 0.12, 300, False), (None, 0.05, 900, False),
    ({"awake": True, "low_streak": 0}, 0.08, 600, True), ({"awake": True, "low_streak": 1}, 0.06, 600, False),
    ({"awake": True, "low_streak": 1}, 0.09, 600, True)])
def test_timing_wakes_on_share_and_count_and_sleeps_after_two_low_cycles(prev, share, n, awake):
    assert return_timing.gate(prev, share, n, R["timing"])["awake"] is awake


def test_timing_sends_just_before_the_drop_and_never_on_flat_curves():
    x = pd.DataFrame({"overdue_ratio": [1.6, 2.6, 0.9, 1.6], "interval_shrunk": [7.0, 7.0, 7.0, 7.0],
                      "days_since_last": [11.0, 18.0, 6.0, 11.0], "gap_cv": 0.2, "n_gaps": 9.0, "trips_365": 40.0,
                      "contribution_365": 1e6, "recent_share": 0.3, "trend": 1.0, "treated": 0.0},
                     index=["near", "late", "early", "flat"])
    sharp = return_timing.due(Curve(2.0), x.loc[["near", "late", "early"]], R["timing"])
    assert sharp["sharp"].all() and sharp["due"].tolist() == [True, False, False]
    flat = return_timing.due(Curve(None), x.loc[["flat"]], R["timing"])
    assert not flat["sharp"].any() and not flat["due"].any()


def test_awake_timing_brings_regular_members_in_early_on_the_challenger_slice(world, monkeypatch):
    ds, lines, _ = world
    monkeypatch.setattr(return_timing, "regular", lambda fr, r: pd.Series(True, index=fr.index))
    ml = {"rules": R, "phase": 0, "timing": {"used": True, "model": Curve(3.0), "share_members": 1.0}}
    scored, _ = build_targeting({**ds, "wbk_ml": ml}, lines, _cfg(), T0, b"wbk")
    rule, _ = build_targeting(ds, lines, _cfg(), T0, b"wbk")
    surv = scored[scored["source"] == winback_targeting.SURVIVAL]
    assert len(surv) and surv["eligible"].all() and surv["segment"].str.endswith("|survival").all()
    assert not set(surv["account_id"]) & set(rule.loc[rule["eligible"], "account_id"])
    assert set(rule.loc[rule["account_id"].isin(surv["account_id"]), "ineligible_reason"]) <= {
        winback.STILL_ACTIVE, "not_lapsed_vs_own_cycle"}


def test_survival_timing_is_adopted_only_when_its_lower_bound_beats_the_rule(tmp_path):
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(WB), GOV, b"wbk")
    a = {"ml": {}}
    win = {"survival": {"est": 9000.0, "ci": [6000.0, 12000.0], "n_treated": 50},
           "aturan": {"est": 4000.0, "ci": [1000.0, 7000.0], "n_treated": 400}}
    wbk_ml._adopt(eng.ctx, a, win)
    assert eng.state["wbk_ml"]["timing_adopted"] and a["ml"]["timing_adopted"]
    lose = {**win, "survival": {"est": 5000.0, "ci": [2000.0, 8000.0], "n_treated": 50}}
    wbk_ml._adopt(eng.ctx, a, lose)
    assert not eng.state["wbk_ml"]["timing_adopted"]


def test_launch_records_sleeping_timing_state(world, tmp_path):
    ds, lines, info = world
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "wbk_ml": {**GOV["wbk_ml"], "p_min": 0.0, "p_max": 0.99}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(WB), gov, b"wbk")
    assert eng.step(ds, lines, info, T0)["action"] == "LAUNCH"
    a = eng.state["active"]
    assert a["ml"]["phase"] == 1 and a["ml"]["timing"]["awake"] is False
    assert eng.state["wbk_ml"]["timing"]["share"] < R["timing"]["wake_share"]
    assert eng.state["registry"][-1]["ml_phase"] == 1


def test_phases_run_one_after_another_without_manual_step(world, tmp_path, monkeypatch):
    ds, lines, info = world
    monkeypatch.setattr(uplift_model, "validate", lambda df, fold, m, cols=None: {
        "ok": True, "top_half_effect": 1.0, "bottom_half_effect": 0.0, "overall_effect": 0.5,
        "n_treated": int((df["z"] == 1).sum()), "n_control": int((df["z"] == 0).sum())})
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0,
           "wbk_ml": {**GOV["wbk_ml"], "p_min": 0.0, "p_max": 0.99, "bandit_rounds": 1, "uplift_explore_share": 1.0}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(WB), gov, b"wbk-phases")
    d, seen = pd.Timestamp("2025-06-02"), []
    while d <= pd.Timestamp("2026-10-31") and len([e for e in eng.state.get("registry", []) if e.get("result")]) < 2:
        r = eng.step(ds, lines, info, d)
        if r["action"] == "LAUNCH":
            seen.append(eng.state["active"]["ml"]["phase"])
        d += pd.Timedelta(days=7)
    assert seen == [1, 2]
    assert [e["ml_phase"] for e in eng.state["registry"]] == [1, 2]
    report = Path(eng.state["registry"][1]["learning"]["outcomes_run"]) / "data_science__evaluation_report.md"
    assert "Machine learning WBK" in report.read_text(encoding="utf-8")
    ml = wbk_ml.attach(eng.ctx, ds, lines, d)["wbk_ml"]
    assert ml["phase"] == 3 and set(ml["discount_shares"]) == {"diskon_10", "diskon_15"}
    assert winback.ALL_CATEGORY in eng.state["excluded"] and winback.ALL_CATEGORY not in wbk_ml.excluded(eng.ctx, ml)
    plan = {"cfg": {"offer": {"discount_pct": 10}}, "face_value_max": 10000.0}
    mp = wbk_ml.on_launch(eng.ctx, {"wbk_ml": ml}, pd.DataFrame({"account_id": [f"A{i}" for i in range(400)]}), plan, "E")
    assert set(mp["discount_pct"]) == {10, 15} and plan["face_value_max"] == 15000.0
