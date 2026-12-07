import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application import supplier_planning
from hp.application.dataset_service import CHAMPION_SLICE, build_targeting
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import sup_ml
from hp.domain.ml import supplier_propensity, supplier_targeting, uplift_model
from hp.domain.sales.transactions import prepare_lines
from hp.domain.supplier import sku_promo
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
SUP = json.loads((ROOT / "config/supplier_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False}
T0 = "2026-06-01"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    cat = lines.groupby("category")["contribution"].sum().idxmax()
    code = ds["products"].loc[ds["products"]["category"] == cat, "supplier"].value_counts().index[0]
    promo = {"promo_id": "SP-1", "supplier": "PT Contoh", "supplier_code": code, "discount_pct": 10,
             "funded_share": 0.5, "valid_from": "2026-05-01", "valid_to": "2026-06-30"}
    return ds, lines, info, promo


def _eng(tmp_path, promo, **ml):
    gov = {**LOOSE, "sup_ml": {**GOV["sup_ml"], **ml}}
    return DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy({**SUP, "supplier": {"promos": [promo]}}), gov, b"sup")


def _cfg(promo):
    return supplier_planning.promo_cfg({**SUP, "offer": {**SUP["offer"], "category": "SP-1", "discount_pct": 10}},
                                       promo, 0.5)


def test_promo_model_is_validated_out_of_time(world, tmp_path):
    ds, lines, _, promo = world
    ml = sup_ml.attach(_eng(tmp_path, promo).ctx, ds, lines, pd.Timestamp(T0))["sup_ml"]
    v = ml["promos"]["SP-1"]["validation"]
    assert ml["phase"] == 1 and v["usable"] and v["auc"] > 0.6 and v["brier"] < v["brier_base"]


def test_phase1_keeps_uncertain_members_after_margin_gates(world, tmp_path):
    ds, lines, _, promo = world
    d = sup_ml.attach(_eng(tmp_path, promo, p_min=0.05, p_max=0.5).ctx, ds, lines, pd.Timestamp(T0))
    scored, _ = build_targeting(d, lines, _cfg(promo), T0, b"sup")
    reasons = set(scored["ineligible_reason"])
    assert {supplier_targeting.BUYS_ANYWAY, supplier_targeting.UNLIKELY} <= reasons
    e = scored[scored["eligible"]]
    assert len(e) and e["p_buy"].between(0.05, 0.5).all()
    assert sku_promo.SWITCH_LOWERS_MARGIN in reasons


def test_unusable_model_falls_back_to_rules(world, tmp_path):
    ds, lines, _, promo = world
    d = sup_ml.attach(_eng(tmp_path, promo, min_auc=0.999).ctx, ds, lines, pd.Timestamp(T0))
    assert d["sup_ml"]["phase"] == 0 and sup_ml.summary(d["sup_ml"], _cfg(promo))["phase"] == 0
    a, _ = build_targeting(d, lines, _cfg(promo), T0, b"sup")
    b, _ = build_targeting(ds, lines, _cfg(promo), T0, b"sup")
    assert a["eligible"].sum() == b["eligible"].sum() and "p_buy" not in a


def test_launch_records_promo_and_phase(world, tmp_path):
    ds, lines, info, promo = world
    eng = _eng(tmp_path, promo, p_min=0.05, p_max=0.5)
    r = eng.step(ds, lines, info, T0)
    assert r["action"] == "LAUNCH", r
    a, entry = eng.state["active"], eng.state["registry"][-1]
    assert entry["promo"]["promo_id"] == "SP-1" and entry["ml_phase"] == 1 and a["ml"]["promo"] == "SP-1"
    md = sup_ml.report(eng.ctx, ds, pd.DataFrame(), {**a, "ml": dict(a["ml"])}, None, 2)
    assert "## Machine learning SUP" in md and any("didanai supplier" in x for x in md)


def test_phase_two_is_the_last_phase(world, tmp_path, monkeypatch):
    ds, lines, _, promo = world
    monkeypatch.setattr(uplift_model, "validate", lambda df, fold, m, cols=None: {
        "ok": True, "top_half_effect": 1.0, "bottom_half_effect": 0.0, "overall_effect": 0.5,
        "n_treated": int((df["z"] == 1).sum()), "n_control": int((df["z"] == 0).sum())})
    monkeypatch.setattr(sup_ml, "uplift_frame", lambda ctx, lines, products, done, r: pd.DataFrame(
        {**{c: [1.0, 2.0, 3.0, 4.0] for c in supplier_propensity.FEATURES}, "z": [1, 0, 1, 0],
         "net": [5.0, 1.0, 6.0, 2.0]}))
    eng = _eng(tmp_path, promo)
    base = {"category": "SP-1", "promo": promo, "result": {"decision": "STOP_NEGLIGIBLE", "est": 1.0, "ci": [-5.0, 7.0]},
            "learning": {"outcomes_run": "x"}}
    eng.state["registry"] = [{**base, "experiment_id": "S1", "ml_phase": 1}]
    eng.state["excluded"]["SP-1"] = "ALL"
    ml = sup_ml.attach(eng.ctx, ds, lines, pd.Timestamp(T0))["sup_ml"]
    assert ml["phase"] == 2 and "SP-1" not in sup_ml.excluded(eng.ctx, ml)
    eng.state["registry"].append({**base, "experiment_id": "S2", "ml_phase": 2})
    ml = sup_ml.attach(eng.ctx, ds, lines, pd.Timestamp(T0))["sup_ml"]
    assert ml["phase"] == 2 and "discount_shares" not in ml and "SP-1" in sup_ml.excluded(eng.ctx, ml)


def test_challenger_slice_only_on_champion_promo(world, tmp_path):
    ds, lines, _, promo = world
    eng = _eng(tmp_path, promo)
    eng.state["production"] = [{"category": "SP-1", "experiment_id": "P1", "cfg": _cfg(promo)}]
    d = sup_ml.attach(eng.ctx, ds, lines, pd.Timestamp(T0))
    assert d["sup_slice"] == {"share": 0.2, "keep": "challenger", "cats": ["SP-1"]}
    got, _ = build_targeting(d, lines, _cfg(promo), T0, b"sup")
    assert CHAMPION_SLICE in set(got["ineligible_reason"])
