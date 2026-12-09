import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application import availability_planning, availability_service
from hp.application.dataset_service import build_targeting
from hp.application.decision_engine import DecisionEngine
from hp.application.planners import planner_for
from hp.domain.availability import recovery
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
CFG = json.loads((ROOT / "config/availability_config.json").read_text(encoding="utf-8"))
T0 = "2026-04-06"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return {**ds, "stock_date": pd.Timestamp(T0)}, lines, info


def test_only_favorites_out_at_home_store_are_at_risk():
    fav = pd.DataFrame({"account_id": ["a", "a", "b", "c"], "sku": ["X", "Y", "X", "X"], "category": "C",
                        "days": [5, 4, 5, 1], "rank": [1, 2, 1, 1]})
    acc = pd.DataFrame({"account_id": ["a", "b", "c"], "home_store_id": ["S1", "S2", "S1"]})
    out = pd.DataFrame({"store_id": ["S1"], "sku": ["X"]})
    r = recovery.at_risk(fav, acc, out, 3)
    assert r[["account_id", "sku"]].values.tolist() == [["a", "X"]]
    assert recovery.at_risk(fav, acc, None, 3).empty


def test_options_rank_substitutes_and_mark_brand():
    risk = pd.DataFrame({"account_id": ["a"], "sku": ["X"], "category": ["C"], "days": [5], "rank": [1], "home": ["S1"]})
    pairs = pd.DataFrame({"category": "C", "sku": ["X", "X", "X"], "substitute": ["P", "Q", "R"],
                          "score": [0.9, 0.5, 0.1]})
    brands = pd.Series({"X": "B1", "P": "B2", "Q": "B1", "R": "B3"})
    o = recovery.options(risk, pairs, 2, brands)
    assert o["sku"].tolist() == ["P", "Q"] and o["rank"].tolist() == [0, 1] and (o["anchor_sku"] == "X").all()
    assert o["segment"].tolist() == [recovery.segment(False), recovery.segment(True)]
    why = recovery.failed(pd.DataFrame({"account_id": ["a", "b", "c"]}), risk.assign(account_id=["b"]), o, True)
    assert why.to_dict() == {"b": recovery.NO_SUBSTITUTE, "c": recovery.FAV_IN_STOCK}
    assert set(recovery.failed(pd.DataFrame({"account_id": ["a"]}), risk, o, False)) == {recovery.NO_STOCK_DATA}


def test_stale_or_missing_stock_data_keeps_avr_asleep(world):
    ds, lines, _ = world
    r = recovery.rules(CFG)
    assert availability_service.stock_status(ds, T0, r)["available"]
    old = {**ds, "stock_date": pd.Timestamp(T0) - pd.Timedelta(days=5)}
    assert not availability_service.stock_status(old, T0, r)["available"]
    future = {**ds, "stock_date": pd.Timestamp(T0) + pd.Timedelta(days=3)}
    assert "lebih baru" in availability_service.stock_status(future, T0, r)["reason"]
    blocked = availability_planning.plan_cycle(future, lines, CFG, GOV, T0, b"x")
    assert blocked["status"] == "NO_GO" and "lebih baru" in blocked["reasons"][0]
    nodata = {k: v for k, v in ds.items() if k not in ("stockout", "stock_date")}
    out = availability_planning.plan_cycle(nodata, lines, CFG, GOV, T0, b"x")
    assert out["status"] == "NO_GO" and "Data stok" in out["reasons"][0]
    few = availability_planning.readiness(ds, lines, {**CFG, "availability": {"min_at_risk": 10 ** 6}}, T0)
    assert not few["ready"] and "syarat" in few["reason"]


def test_targeting_offers_in_stock_substitute_for_out_of_stock_favorite(world):
    ds, lines, _ = world
    cfg = copy.deepcopy(CFG)
    cfg["offer"]["discount_pct"] = 5
    cfg["eligibility"]["min_margin_after_discount"] = 0.0
    scored, meta = build_targeting(ds, lines, cfg, T0, b"x")
    e = scored[scored["eligible"]]
    assert len(e) > 0 and meta["availability"]["members_favorite_out"] > 0
    assert (e["anchor_sku"] != e["sku"]).all() and set(e["source"]) == {recovery.SOURCE}
    home = ds["accounts"].set_index(ds["accounts"]["account_id"].astype(str))["home_store_id"].astype(str)
    carried = set(zip(ds["store_sku"]["store_id"].astype(str), ds["store_sku"]["sku"].astype(str)))
    out = set(zip(ds["stockout"]["store_id"].astype(str), ds["stockout"]["sku"].astype(str)))
    ids = e["account_id"].astype(str)
    assert all((home[a], s) in carried for a, s in zip(ids, e["sku"].astype(str)))
    assert all((home[a], s) in out for a, s in zip(ids, e["anchor_sku"].astype(str)))
    reasons = set(scored.loc[~scored["eligible"], "ineligible_reason"])
    assert recovery.FAV_IN_STOCK in reasons


def test_planner_is_registered_and_engine_launches(world, tmp_path):
    ds, lines, info = world
    assert planner_for(CFG) is availability_planning
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "nba": {**GOV["nba"], "enabled": False}}
    cfg = copy.deepcopy(CFG)
    cfg["availability"].update({"min_due_ratio": 0.0, "max_due_ratio": 99.0})
    eng = DecisionEngine(FileEngineStorage(tmp_path), cfg, gov, b"av-test")
    r = eng.step(ds, lines, info, T0)
    assert r["action"] == "LAUNCH", r
    assert "Pemulihan stok" in r["rationale"] and "rasio" in r["rationale"]
    run = Path(eng.state["active"]["plan_dir"])
    mp = pd.read_csv(run / "id_mapping_RESTRICTED.csv", dtype=str)
    assert "anchor_sku" in mp and (mp["anchor_sku"] != mp["sku"]).all()
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv", dtype=str)
    assert "anchor_sku" in pay and (pay["source"] == recovery.SOURCE).all()
    app_only = copy.deepcopy(CFG)
    app_only["eligibility"]["require_app_active"] = True
    tiny = DecisionEngine(FileEngineStorage(tmp_path / "tiny"), app_only, gov, b"av-test")
    assert tiny.step(ds, lines, info, T0)["action"] == "NO_GO"
