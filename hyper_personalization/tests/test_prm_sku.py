import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import planning_service, sku_promotion_planning
from hp.application.dataset_service import offer_skus
from hp.application.decision_engine import DecisionEngine
from hp.application.planners import planner_for
from hp.domain.sales.transactions import prepare_lines
from hp.domain.simulation import members
from hp.domain.targeting import sku_personal
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
SECRET = b"prm-sku-test"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _lines(rows):
    df = pd.DataFrame(rows, columns=["account_id", "sku", "category", "ts", "qty", "net_sales", "contribution"])
    df["ts"] = pd.to_datetime(df["ts"])
    df["date"] = df["ts"].dt.normalize()
    df["store_id"] = "S1"
    df["txn_id"] = df["account_id"] + "|" + df["ts"].astype(str)
    return df


def test_favorite_is_most_frequent_sku_with_overdue_ratio():
    rows = [("A", "MILK", "DAIRY", f"2026-0{m}-0{d}", 1, 10000, 3000) for m, d in ((1, 1), (1, 8), (2, 1), (2, 8))]
    rows += [("A", "EGG", "DAIRY", "2026-01-03", 1, 20000, 5000)]
    fav = sku_personal.favorite(_lines(rows), "2026-04-01", 365, 0.0).set_index("account_id")
    assert fav.loc["A", "sku"] == "MILK" and fav.loc["A", "n_sku_days"] == 4
    assert fav.loc["A", "sku_category"] == "DAIRY"
    assert fav.loc["A", "overdue_ratio"] > 1.0


def test_only_members_late_on_their_favorite_sku_are_eligible():
    rows = [("LATE", "MILK", "DAIRY", f"2026-01-{d:02d}", 1, 10000, 3000) for d in (1, 8, 15, 22)]
    rows += [("ONTIME", "MILK", "DAIRY", f"2026-03-{d:02d}", 1, 10000, 3000) for d in (1, 8, 15, 22)]
    lines = _lines(rows)
    fav = sku_personal.favorite(lines, "2026-03-25", 365, 0.0)
    econ = sku_personal.economics(lines, "2026-03-25", fav["sku"])
    accounts = pd.DataFrame({"account_id": ["LATE", "ONTIME"], "household_id": ["H1", "H2"], "home_store_id": "S1",
                             "marketing_consent": True, "app_active": True})
    feats = pd.DataFrame({"account_id": ["LATE", "ONTIME"], "trips_365": [10, 10], "recency_days": [5, 3]})
    store_sku = pd.DataFrame({"store_id": ["S1"], "sku": ["MILK"]})
    rules = {**BASE["eligibility"], "discount_pct": 5, "min_margin_after_discount": 0.05}
    e = sku_personal.eligibility(accounts, feats, store_sku, fav, econ, rules).set_index("account_id")
    assert bool(e.loc["LATE", "eligible"])
    assert e.loc["ONTIME", "ineligible_reason"] == sku_personal.NOT_OVERDUE


def test_planner_routes_sku_unit_and_keeps_category_mode():
    assert planner_for(BASE) is sku_promotion_planning
    cat = copy.deepcopy(BASE)
    cat["offer"]["unit"] = "category"
    assert planner_for(cat) is planning_service
    assert not sku_personal.is_sku({**BASE, "program": "winback"})


def test_engine_launches_personal_sku_vouchers_for_late_members(world, tmp_path):
    ds, lines, info = world
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "prm_ml": {**GOV["prm_ml"], "enabled": False}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), gov, SECRET)
    r = eng.step(ds, lines, info, "2026-04-06")
    assert r["action"] == "LAUNCH"
    a = eng.state["active"]
    assert a["category"] == sku_personal.CATEGORY
    run = Path(a["plan_dir"])
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv", dtype={"account_id": str, "sku": str})
    assert len(pay) and pay["sku"].notna().all() and pay["sku"].nunique() > 1
    fav = sku_personal.favorite(lines, "2026-04-06", 365, BASE["targeting"]["interval_shrinkage_k"])
    fav = fav.set_index(fav["account_id"].astype(str))
    assert (pay["sku"].to_numpy() == fav.loc[pay["account_id"], "sku"].to_numpy()).all()
    assert (fav.loc[pay["account_id"], "overdue_ratio"] >= 1.0).all()
    assert (pay["category"].to_numpy() == fav.loc[pay["account_id"], "sku_category"].to_numpy()).all()
    stock = pd.read_csv(run / "store_ops__stock_plan.csv", dtype={"sku": str})
    assert {"store_id", "sku", "vouchers"} <= set(stock.columns) and stock["vouchers"].sum() == len(pay)
    assert set(pay["sku"]) <= set(a["cfg"]["offer"]["skus"])
    assert offer_skus(ds, a["cfg"]) == a["cfg"]["offer"]["skus"]
    cand = pd.read_csv(run / "data_science__category_candidates.csv")
    assert (cand["category"] == sku_personal.CATEGORY).all()


def test_simulated_response_prices_the_voucher_sku(world):
    ds, lines, info = world
    fav = sku_personal.favorite(lines, "2026-04-06", 365, 3.0).head(40)
    pay = pd.DataFrame({"account_id": fav["account_id"].astype(str), "sku": fav["sku"], "category": fav["sku_category"],
                        "valid_from": "2026-04-06", "valid_to": "2026-04-19", "voucher_id": "V", "discount_pct": 5,
                        "max_units": 2})
    v = members.voucher_frame(pay, lines, "2026-05-01")
    econ = sku_personal.economics(lines, "2026-04-06", fav["sku"])
    expect = v["sku"].map(econ["unit_price"]).to_numpy(float)
    assert len(v) == 40 and np.allclose(v["unit_price"].to_numpy(float), expect)
    assert v["p0"].between(0, 1).all()


def test_reminder_first_then_sku_voucher_only_for_members_who_did_not_buy(world, tmp_path):
    ds, lines, info = world
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), gov, SECRET)
    assert eng.step(ds, lines, info, "2026-04-06")["action"] == "LAUNCH"
    a = eng.state["active"]
    first = pd.read_csv(Path(a["plan_dir"]) / "app_team__offer_payload_RESTRICTED.csv", dtype={"sku": str})
    assert (first["discount_pct"] == 0).all() and set(first["channel"]) <= {"in_app_notification", "push", "pos_voucher"}
    assert first["sku"].notna().all()
    step = a["ladder"][0]
    assert step["due"] == "2026-04-13"
    eng.step(ds, lines, info, step["due"])
    step = eng.state["active"]["ladder"][0]
    assert step["sent"]
    v = pd.read_csv(Path(step["run"]) / "app_team__offer_payload_RESTRICTED.csv", dtype={"account_id": str, "sku": str})
    assert len(v) + step["returned"] == len(first)
    assert (v["discount_pct"] == a["cfg"]["offer"]["discount_pct"]).all() and (v["valid_from"] == step["due"]).all()
    bought = lines[(lines["ts"] >= pd.Timestamp("2026-04-06")) & (lines["ts"] < pd.Timestamp(step["due"]))]
    done = set(bought["account_id"].astype(str) + "|" + bought["sku"].astype(str))
    assert not (set(v["account_id"] + "|" + v["sku"]) & done)
