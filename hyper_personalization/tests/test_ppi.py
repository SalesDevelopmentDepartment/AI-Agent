import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import ppi_service, substitute_service, supplier_planning
from hp.application.dataset_service import build_targeting, prm_propensity
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import ppi_choice, ppi_status, prm_ml
from hp.domain.ml import return_propensity as rp
from hp.domain.preference import ppi, sku_choice
from hp.domain.sales.transactions import prepare_lines
from hp.domain.targeting import new_product
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
CMP = json.loads((ROOT / "config/complement_config.json").read_text(encoding="utf-8"))
SUP = json.loads((ROOT / "config/supplier_config.json").read_text(encoding="utf-8"))
PILOT = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
T0 = "2026-04-06"
P = ppi_service.rules(GOV)


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_features_are_bounded_and_relative_to_category_mix(world):
    ds, lines, _ = world
    f = ppi.features(lines, ds["products"], T0)
    assert list(f.columns) == ppi.BASE and len(f) > 1000 and f.notna().all().all()
    assert f["brand_loyalty"].between(0, 1).all() and (f["price_index"] > 0).all()
    assert abs(f["import_rel"].mean()) < 0.05 and f["import_rel"].std() > 0
    assert set(ppi.tier(f["price_index"])) <= {"hemat", "menengah", "premium"}
    old = ppi.features(lines, ds["products"], "2026-01-06")
    assert ppi.stability(f, old)["price_index"] > 0.3


def test_pack_size_sleeps_until_weight_covers_sales(world):
    ds, lines, _ = world
    assert not ppi_service.pack_on(lines, ds["products"], T0, P)[0]
    heavy = ds["products"].assign(weight=100.0 + np.arange(len(ds["products"])))
    on, cover = ppi_service.pack_on(lines, heavy, T0, P)
    assert on and cover == pytest.approx(1.0)
    assert ppi.PACK in ppi_service.frame(lines, heavy, T0, P).columns


def _toy(signal: bool, n=3000, seed=1):
    rng = np.random.default_rng(seed)
    base = rng.normal(size=n)
    pref = rng.normal(size=n)
    logit = base + (2.0 * pref if signal else 0.0)
    df = pd.DataFrame({c: rng.normal(size=n) for c in rp.FEATURES})
    df["interval_shrunk"] = base
    for c in ppi.BASE:
        df[c] = rng.normal(size=n)
    df["promo_rel"] = pref
    df["y"] = (rng.uniform(size=n) < 1 / (1 + np.exp(-logit))).astype(int)
    df["origin"] = np.arange(n) % 3
    return df


def test_ppi_features_are_used_only_when_they_add_signal():
    r = {"min_auc": 0.5, "ppi": P}
    m, v = ppi_service.fit_best(_toy(True), rp.FEATURES, rp.fit, rp.validate, r)
    assert v["ppi"]["used"] and v["ppi"]["gain"] >= 0.005 and "promo_rel" in m.hp_cols
    m, v = ppi_service.fit_best(_toy(False), rp.FEATURES, rp.fit, rp.validate, r)
    assert not v["ppi"]["used"] and m.hp_cols == rp.FEATURES
    x = _toy(True).drop(columns=["y", "origin"])
    m, _ = ppi_service.fit_best(_toy(True), rp.FEATURES, rp.fit, rp.validate, r)
    assert len(rp.predict(m, x)) == len(x) and ppi_service.uses(m)


def test_engine_models_record_the_ppi_decision(world):
    ds, lines, _ = world
    r = prm_ml.rules(GOV, PILOT)
    model, val = prm_propensity(lines, T0, r, None, ds["products"])
    assert val["ppi"]["available"] and val["ppi"]["auc_with"] is not None
    assert (set(model.hp_cols) & set(ppi.BASE)) == (set(ppi.BASE) if val["ppi"]["used"] else set())
    assert ppi_service.summary(val).startswith("fitur preferensi (PPI)")


def test_rerank_prefers_price_and_brand_match():
    pp = pd.DataFrame({"price_index": [0.5, 2.0], "import_rel": [0.0, 0.0], "brand_loyalty": [0.5, 0.5]},
                      index=pd.Index(["A", "B"], name="account_id"))
    prof = sku_choice.Profile.__new__(sku_choice.Profile)
    prof.rel = pd.Series({"CHEAP": np.log(0.5), "DEAR": np.log(2.0)})
    prof.brand = pd.Series({"CHEAP": "X", "DEAR": "Y"})
    prof.imported = pd.Series({"CHEAP": False, "DEAR": False})
    prof.brands, prof.pp = set(), pp
    opts = pd.DataFrame({"account_id": ["A", "A", "B", "B"], "sku": ["DEAR", "CHEAP", "CHEAP", "DEAR"],
                         "sku_category": "C", "rank": [0, 1, 0, 1]})
    top = sku_choice.rerank(opts, prof).drop_duplicates("account_id").set_index("account_id")["sku"]
    assert top.to_dict() == {"A": "CHEAP", "B": "DEAR"}
    keep = sku_choice.rerank(opts, prof, members=["B"]).drop_duplicates("account_id").set_index("account_id")["sku"]
    assert keep["A"] == "DEAR" and keep["B"] == "DEAR"
    prof.brands = {("A", "Y")}
    assert sku_choice.score(opts, prof).iloc[0] > -abs(np.log(2.0) - np.log(0.5))


def test_paired_backtest_needs_a_positive_lower_bound():
    rng = np.random.default_rng(0)
    rule = rng.uniform(size=500) < 0.2
    better = rule | (rng.uniform(size=500) < 0.2)
    assert sku_choice.paired(better, rule)["passes"]
    assert not sku_choice.paired(rule, rule)["passes"]
    assert not sku_choice.paired(rule[:10], rule[:10])["available"]


def _cmp_engine(tmp_path, ds_lines):
    cfg = copy.deepcopy(CMP)
    cfg["new_product"].update({"max_due_ratio": 99.0, "min_due_ratio": 0.0})
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "nba": {**GOV["nba"], "enabled": False}}
    return DecisionEngine(FileEngineStorage(tmp_path), cfg, gov, b"np-test")


def test_sku_choice_sleeps_then_wakes_as_challenger_slice(world, tmp_path, monkeypatch):
    ds, lines, info = world
    eng = _cmp_engine(tmp_path, lines)
    d = ppi_choice.attach(eng.ctx, ds, lines, pd.Timestamp(T0))
    st = ppi_choice.state(eng.ctx)
    assert "backtest" in st and ("ppi_choice" in d) == (st["stage"] != ppi_choice.SLEEP)
    st.update(stage=ppi_choice.SLEEP, checked=None)
    monkeypatch.setattr(ppi_choice, "backtest", lambda *a, **k: {"available": True, "passes": True, "hit_ppi": 0.3,
                                                                 "hit_rule": 0.2, "n": 100, "diff": 0.1,
                                                                 "ci": [0.05, 0.15], "as_of": T0})
    r = eng.step(ds, lines, info, T0)
    assert r["action"] == "LAUNCH", r
    assert ppi_choice.state(eng.ctx)["stage"] == ppi_choice.CHALLENGER
    mp = pd.read_csv(Path(eng.state["active"]["plan_dir"]) / "id_mapping_RESTRICTED.csv", dtype=str)
    share = (mp["sku_choice"] == sku_choice.PPI_ARM).mean()
    assert set(mp["sku_choice"]) == {sku_choice.PPI_ARM, sku_choice.RULE_ARM} and 0.1 < share < 0.3
    res = {"arms": {sku_choice.PPI_ARM: {"est": 900.0, "ci": [600.0, 1200.0], "n": 50},
                    sku_choice.RULE_ARM: {"est": 400.0, "ci": [100.0, 700.0], "n": 200}}}
    ppi_choice._decide(eng.ctx, res, eng.state["active"])
    assert ppi_choice.state(eng.ctx)["stage"] == ppi_choice.ADOPTED
    d = ppi_choice.attach(eng.ctx, ds, lines, pd.Timestamp(T0), "production")
    assert d["ppi_choice"]["stage"] == ppi_choice.ADOPTED


def test_status_report_lists_model_use_and_pack(world, tmp_path):
    ds, lines, _ = world
    eng = _cmp_engine(tmp_path, lines)
    ppi_status.record(eng.ctx, ds, lines, T0)
    a = {"ml": {"propensity": {"ppi": {"available": True, "used": True, "auc_without": 0.7, "auc_with": 0.72}}}}
    md = ppi_status.report(eng.ctx, a)
    assert any("PPI) dipakai" in x for x in md) and any("Ukuran kemasan: tidur" in x for x in md)
    assert ppi_status.models(a["ml"])[0]["used"]


def test_internal_supplier_code_is_not_a_supplier_promo(world):
    ds, lines, _ = world
    promo = {"promo_id": "OWN", "supplier": "PEPITO PROJECT", "supplier_code": ppi.INTERNAL_SUPPLIER, "discount_pct": 10,
             "valid_from": "2026-03-01", "valid_to": "2026-05-01"}
    p = supplier_planning.plan_cycle(ds, lines, {**SUP, "supplier": {"promos": [promo]}},
                                     {**GOV, "sup_ml": {"enabled": False}}, T0, b"sup", {}, [])
    assert p["status"] == "NO_GO" and p["candidates"].loc[0, "status"] == supplier_planning.INTERNAL


def test_substitute_backtest_reports_ppi_ordering(world):
    ds, lines, _ = world
    r = substitute_service.rules(GOV)
    res = substitute_service.backtest(lines, T0, r, products=ds["products"], ppi=P)
    assert "ppi" in res
    alts = substitute_service.recommend(lines, T0, r, None, ds["products"], {**P, "use": True})
    base = substitute_service.recommend(lines, T0, r, None, ds["products"])
    assert len(alts) and set(alts.columns) == set(base.columns)
    assert alts.groupby(["account_id", "sku"]).size().max() <= r["k"]


def test_benefit_preference_sleeps_until_prm_and_loy_tests_finish(tmp_path, world):
    ds, lines, _ = world
    res = ppi_service.benefit_preference([FileEngineStorage(tmp_path)], lines, ds["products"], GOV)
    assert not res["awake"] and "PRM" in res["reason"] and "LOY" in res["reason"]
    assert "Belum aktif" in "\n".join(ppi_service.benefit_lines(res))
