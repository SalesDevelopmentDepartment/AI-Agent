import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application.dataset_service import PROPENSITY_HIGH, PROPENSITY_LOW, build_targeting, prm_propensity
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import prm_ml
from hp.domain.ml import discount_arms, sku_propensity, uplift_model
from hp.domain.sales.transactions import prepare_lines
from hp.domain.targeting import sku_personal
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
R = prm_ml.rules(GOV, BASE)


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=3000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_propensity_model_learns_from_history_and_is_validated_out_of_time(world):
    _, lines, _ = world
    df = sku_propensity.training(lines, "2026-04-06", 14, 3, 28, 3, 3.0, 50000)
    assert set(sku_propensity.FEATURES) <= set(df.columns) and df["origin"].nunique() == 3
    v = sku_propensity.validate(df)
    assert v["ok"] and v["auc"] > 0.6 and v["brier"] < v["brier_base"]


def test_phase1_replaces_overdue_rule_with_buy_probability_zone(world):
    ds, lines, _ = world
    cfg = copy.deepcopy(BASE)
    cfg["offer"]["discount_pct"] = 5
    cfg["eligibility"]["min_margin_after_discount"] = 0.05
    model, val = prm_propensity(lines, "2026-04-06", R)
    assert val["usable"] and model is not None
    scored, _ = build_targeting({**ds, "prm_ml": {"rules": R, "phase": 1}}, lines, cfg, "2026-04-06", b"ml")
    reasons = set(scored["ineligible_reason"])
    assert {PROPENSITY_HIGH, PROPENSITY_LOW} & reasons and sku_personal.NOT_OVERDUE not in reasons
    e = scored[scored["eligible"]]
    assert len(e) and e["p_buy"].between(R["p_min"], R["p_max"]).all()
    rule, _ = build_targeting(ds, lines, cfg, "2026-04-06", b"ml")
    assert sku_personal.NOT_OVERDUE in set(rule["ineligible_reason"])


def _uplift_df(n=4000, seed=1, signal=True):
    rng = np.random.default_rng(seed)
    x = pd.DataFrame(rng.normal(size=(n, len(sku_propensity.FEATURES))), columns=sku_propensity.FEATURES)
    z = rng.integers(0, 2, n)
    effect = np.where(x["recency_days"] > 0, 20000.0, -5000.0) if signal else 0.0
    net = 50000 + 10000 * x["trips_365"] + z * effect + rng.normal(0, 8000, n)
    return x.assign(z=z, net=net).set_axis([f"A{i}" for i in range(n)])


def test_uplift_model_is_accepted_only_when_it_separates_who_is_moved():
    df = _uplift_df()
    fold = (np.arange(len(df)) % 2)
    v = uplift_model.validate(df, fold, 200)
    assert v["ok"] and v["top_half_effect"] > v["bottom_half_effect"]
    u = uplift_model.predict(uplift_model.fit(df), df)
    assert u[df["recency_days"] > 0].mean() > u[df["recency_days"] <= 0].mean()
    small = uplift_model.validate(df.head(100), fold[:100], 200)
    assert not small["ok"] and "kurang" in small["reason"]


def test_bandit_shifts_share_to_more_profitable_discount_and_assignment_is_stable():
    hist = [{"discount_pct": 5, "est": -3000, "ci": [-6000, 0]}, {"discount_pct": 10, "est": 8000, "ci": [5000, 11000]},
            {"discount_pct": 15, "est": 1000, "ci": [-2000, 4000]}]
    sh = discount_arms.shares(hist, [5, 10, 15], 0.1)
    assert max(sh, key=sh.get) == "diskon_10" and min(sh.values()) >= 0.099
    ids = [f"A{i}" for i in range(5000)]
    a1, a2 = discount_arms.assign(ids, sh, b"s", "E"), discount_arms.assign(ids, sh, b"s", "E")
    assert (a1 == a2).all() and set(a1) == {5, 10, 15}
    assert abs((a1 == 10).mean() - sh["diskon_10"]) < 0.03


def test_next_phase_follows_completed_phase():
    assert prm_ml.target_phase([]) == 1
    assert prm_ml.target_phase([{"ml_phase": 1}]) == 2
    assert prm_ml.target_phase([{"ml_phase": 1}, {"ml_phase": 2}]) == 3
    assert prm_ml.target_phase([{"ml_phase": 3}]) == 3


def test_phases_run_one_after_another_without_manual_step(world, tmp_path, monkeypatch):
    ds, lines, info = world
    monkeypatch.setattr(uplift_model, "validate", lambda df, fold, m, cols=None: {
        "ok": True, "top_half_effect": 1.0, "bottom_half_effect": 0.0, "overall_effect": 0.5,
        "n_treated": int((df["z"] == 1).sum()), "n_control": int((df["z"] == 0).sum())})
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "prm_ml": {**GOV["prm_ml"], "bandit_rounds": 1}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), gov, b"ml-phases")
    d, seen = pd.Timestamp("2025-04-07"), []
    while d <= pd.Timestamp("2026-10-01"):
        r = eng.step(ds, lines, info, d)
        if r["action"] == "LAUNCH":
            seen.append(eng.state["active"]["ml"]["phase"])
            if seen[-1] == 3:
                break
        d += pd.Timedelta(days=7)
    assert seen == [1, 2, 3]
    a = eng.state["active"]
    assert set(a["ml"]["discount_shares"]) == {"diskon_5", "diskon_10", "diskon_15"}
    mp = pd.read_csv(Path(a["plan_dir"]) / "id_mapping_RESTRICTED.csv")
    assert set(mp["discount_pct"]) <= {5, 10, 15} and mp["discount_pct"].nunique() > 1
    assert [e["ml_phase"] for e in eng.state["registry"]] == [1, 2, 3]
    report = (Path(eng.state["registry"][1]["learning"]["outcomes_run"]) / "data_science__evaluation_report.md")
    assert "Machine learning PRM" in report.read_text(encoding="utf-8")


def test_non_app_members_add_training_rows_without_being_targeted(world):
    ds, lines, _ = world
    other = synthetic.generate(n_accounts=1500, seed=9)
    extra, _ = prepare_lines(other["lines"], other["products"])
    extra = extra.assign(account_id="X" + extra["account_id"].astype(str))
    _, base = prm_propensity(lines, "2026-04-06", R)
    _, both = prm_propensity(lines, "2026-04-06", R, extra)
    assert base["rows_non_app"] == 0 and both["rows_non_app"] > 0 and both["n_train"] > base["n_train"]
    cfg = copy.deepcopy(BASE)
    cfg["offer"]["discount_pct"] = 5
    cfg["eligibility"]["min_margin_after_discount"] = 0.05
    scored, _ = build_targeting({**ds, "train_lines": extra, "prm_ml": {"rules": R, "phase": 1}}, lines, cfg,
                                "2026-04-06", b"ml")
    assert not scored["account_id"].astype(str).str.startswith("X").any()


def test_challenger_and_champion_split_members_without_overlap(world):
    from hp.application.dataset_service import CHALLENGER_SLICE, CHAMPION_SLICE
    ds, lines, _ = world
    cfg = copy.deepcopy(BASE)
    cfg["offer"]["discount_pct"] = 5
    cfg["eligibility"]["min_margin_after_discount"] = 0.05
    base = {**ds, "prm_ml": {"rules": R, "phase": 1}}
    ch, _ = build_targeting({**base, "prm_slice": {"share": 0.2, "keep": "challenger"}}, lines, cfg, "2026-04-06", b"s")
    pr, _ = build_targeting({**base, "prm_slice": {"share": 0.2, "keep": "champion"}}, lines, cfg, "2026-04-06", b"s")
    a, b = set(ch.loc[ch["eligible"], "account_id"]), set(pr.loc[pr["eligible"], "account_id"])
    assert a and b and not a & b
    assert CHAMPION_SLICE in set(ch["ineligible_reason"]) and CHALLENGER_SLICE in set(pr["ineligible_reason"])


def _ctx_with_champion(tmp_path, est):
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, b"cc")
    eng.state["production"].append({"category": sku_personal.CATEGORY, "experiment_id": "OLD", "est": est,
                                    "ci": [est - 1000, est + 1000], "cfg": BASE})
    eng.state.setdefault("registry", []).append({"experiment_id": "OLD", "status": "produksi"})
    return eng.ctx


@pytest.mark.parametrize("lo,replaced", [(6000.0, True), (3000.0, False)])
def test_challenger_replaces_champion_only_when_lower_bound_beats_it(tmp_path, lo, replaced):
    from hp.application.engine.outcome_policy import apply_outcome
    ctx = _ctx_with_champion(tmp_path, 5000.0)
    a = {"category": sku_personal.CATEGORY, "cfg": BASE, "experiment_id": "NEW", "face_value_max": 1000.0,
         "last_estimate": {"est": lo + 2000, "ci": [lo, lo + 4000]}, "ml": {"phase": 2}, "policy_version": "v"}
    apply_outcome(ctx, "SCALE_UP_CONTROLLED", a, pd.Timestamp("2026-06-01"))
    prod = [p["experiment_id"] for p in ctx.state["production"]]
    assert prod == (["NEW"] if replaced else ["OLD"])
    assert bool(a.get("champion_kept")) is (not replaced)
    if replaced:
        assert ctx.state["retired_production"][0]["replaced_by"] == "NEW"
        assert ctx.state["registry"][0]["status"] == "digantikan"


def test_next_phase_may_start_as_challenger_while_champion_runs(tmp_path):
    ctx = _ctx_with_champion(tmp_path, 5000.0)
    ctx.state["excluded"][sku_personal.CATEGORY] = "ALL"
    ctx.state["registry"][0].update({"category": sku_personal.CATEGORY, "result": {"decision": "SCALE_UP_CONTROLLED"},
                                     "learning": {"outcomes_run": "x"}, "ml_phase": 1})
    ml = {"phase": 2, "rules": R}
    assert sku_personal.CATEGORY not in prm_ml.excluded(ctx, ml)
    assert sku_personal.CATEGORY in prm_ml.excluded(ctx, {**ml, "phase": 1})


def test_stage1_evaluation_reports_early_check_for_next_phase(world, tmp_path):
    ds, lines, info = world
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "prm_ml": {**GOV["prm_ml"], "uplift_min_per_arm": 20}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), gov, b"early")
    assert eng.step(ds, lines, info, "2025-04-07")["action"] == "LAUNCH"
    eng.step(ds, lines, info, eng.state["active"]["c1_end"])
    run = next(Path(tmp_path).glob("*_eval_stage1"))
    assert "Pengecekan awal Fase 2" in (run / "data_science__evaluation_report.md").read_text(encoding="utf-8")
    assert any(h["event"] == "ML_EARLY_CHECK" and h["next_phase"] == 2 for h in eng.state["history"])
