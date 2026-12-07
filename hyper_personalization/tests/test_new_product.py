import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from hp.application import complement_planning
from hp.application.dataset_service import discovery_model
from hp.application.decision_engine import DecisionEngine
from hp.application.planners import planner_for
from hp.domain.offer import ladder
from hp.domain.sales.transactions import prepare_lines
from hp.domain.simulation import programs as sim_programs
from hp.domain.targeting import new_product
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.cli import programs

ROOT = Path(__file__).resolve().parents[1]
CMP = json.loads((ROOT / "config/complement_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
AS_OF = "2026-04-01"
R = {**new_product.rules(CMP), "min_support": 0.0}


def _lines():
    rows = []

    def trip(acc, day, items):
        for sku, cat in items:
            rows.append((acc, sku, cat, f"2026-{day}", 1, 10000, 3000))

    for i in range(20):
        for k, day in enumerate(("01-05", "01-20", "02-05", "02-20")):
            trip(f"P{i}", day, [("C1", "COFFEE"), ("S1" if i < 15 or k else "S2", "SUGAR")])
    for i in range(20):
        for day in ("01-06", "01-21", "02-06"):
            trip(f"Q{i}", day, [("X1", "SOAP")])
    for i in range(5):
        for day in ("01-07", "01-22", "02-07"):
            trip(f"R{i}", day, [("C1", "COFFEE")])
        trip(f"R{i}", "02-25", [("X1", "SOAP")])
    for day in ("01-08", "01-23", "02-08", "02-23"):
        trip("T", day, [("C1", "COFFEE")])
        trip("U", day, [("C1", "COFFEE"), ("S1", "SUGAR")])
    df = pd.DataFrame(rows, columns=["account_id", "sku", "category", "ts", "qty", "net_sales", "contribution"])
    df["ts"] = pd.to_datetime(df["ts"])
    df["date"] = df["ts"].dt.normalize()
    df["store_id"] = "S1"
    df["txn_id"] = df["account_id"] + "|" + df["ts"].astype(str)
    return df


def _options(lines):
    share, sim = discovery_model(lines, AS_OF, 365)
    return new_product.options(lines, AS_OF, R, None, share, sim)


def test_complement_comes_first_and_discovery_fills_members_without_complement():
    o = _options(_lines())
    t = o[o["account_id"] == "T"]
    assert set(t["source"]) == {new_product.COMPLEMENT} and set(t["sku_category"]) == {"SUGAR"}
    assert set(t["anchor_category"]) == {"COFFEE"} and (t["affinity"] > 0.5).all()
    assert t.iloc[0]["sku"] == "S1" and list(t["sku"]) == ["S1", "S2"]
    u = o[o["account_id"] == "U"]
    assert set(u["source"]) == {new_product.DISCOVERY} and set(u["sku_category"]) == {"SOAP"}
    assert (u["affinity"] <= 0.5).all()
    assert not ((o["account_id"] == "T") & (o["source"] == new_product.DISCOVERY)).any()


def test_offer_is_one_sku_of_a_category_the_member_never_bought():
    lines = _lines()
    o = _options(lines)
    bought = set(zip(lines["account_id"], lines["category"]))
    assert not any((a, c) in bought for a, c in zip(o["account_id"], o["sku_category"]))


def test_pick_falls_back_to_next_sku_when_home_store_lacks_the_top_one():
    o = _options(_lines())
    accounts = pd.DataFrame({"account_id": ["T"], "home_store_id": ["S9"]})
    margin = pd.Series({"S1": 0.3, "S2": 0.3, "X1": 0.3})
    chosen, failed = new_product.pick(o[o["account_id"] == "T"], accounts,
                                      pd.DataFrame({"store_id": ["S9"], "sku": ["S2"]}), margin, 5, 0.05)
    assert chosen.set_index("account_id").loc["T", "sku"] == "S2" and failed.empty
    chosen, failed = new_product.pick(o[o["account_id"] == "T"], accounts,
                                      pd.DataFrame({"store_id": ["S9"], "sku": ["S2"]}), pd.Series({"S2": 0.06}), 5, 0.05)
    assert chosen.empty and failed["T"] == new_product.MARGIN_FLOOR
    chosen, failed = new_product.pick(o[o["account_id"] == "T"], accounts,
                                      pd.DataFrame({"store_id": ["S1"], "sku": ["S2"]}), margin, 5, 0.05)
    assert chosen.empty and failed["T"] == new_product.STORE_LACKS


def test_eligibility_waits_until_member_is_near_the_next_trip():
    ids = ["T", "EARLY", "NONE"]
    accounts = pd.DataFrame({"account_id": ids, "household_id": ids, "home_store_id": "S1",
                             "marketing_consent": True, "app_active": True})
    feats = pd.DataFrame({"account_id": ids, "trips_365": [10] * 3, "recency_days": [5] * 3})
    chosen = pd.DataFrame({"account_id": ["T", "EARLY"], "sku": ["S1", "S1"]})
    ratio = pd.Series({"T": 0.9, "EARLY": 0.3, "NONE": 0.9})
    e = new_product.eligibility(accounts, feats, pd.DataFrame({"store_id": ["S1"], "sku": ["S1"]}), chosen,
                                pd.Series(dtype=object), ratio, CMP["eligibility"], R).set_index("account_id")
    assert bool(e.loc["T", "eligible"])
    assert e.loc["EARLY", "ineligible_reason"] == new_product.NOT_DUE
    assert e.loc["NONE", "ineligible_reason"] == new_product.NO_CANDIDATE


def test_segments_split_source_and_fixed_basket():
    o = _options(_lines()).drop_duplicates("account_id").set_index("account_id")
    assert o.loc["T", "segment"] == new_product.segment(new_product.COMPLEMENT, new_product.FIXED)
    assert new_product.label(o.loc["T", "segment"]) == "Pelengkap · keranjang tetap"
    assert new_product.source_of(o.loc["U", "segment"]) == new_product.DISCOVERY


def test_habit_counts_two_separate_purchase_days_of_the_new_category():
    lines = _lines()
    extra = lines[lines["account_id"] == "U"].head(2).assign(account_id="T", ts=pd.to_datetime(["2026-04-03",
                                                                                                 "2026-04-10"]))
    extra = extra.assign(category="SUGAR", date=extra["ts"].dt.normalize())
    h = new_product.habit(pd.concat([lines, extra]), pd.DataFrame({"account_id": ["T", "U"],
                                                                   "sku_category": ["SUGAR", "SOAP"]}),
                          "2026-04-01", "2026-06-01")
    assert list(h) == [True, False]


def test_complement_in_sku_mode_routes_to_new_product_without_reminder_ladder():
    assert planner_for(CMP) is complement_planning and new_product.is_new_product(CMP)
    assert ladder.rules(GOV, CMP) is None
    assert "discovery" in programs.retired("config/governance.json") and "discovery" not in GOV["nba"]["weights"]


def test_discovery_source_gets_trial_term_in_simulation():
    v = pd.DataFrame({"discount_pct": [10.0, 10.0], "program": ["complement", "complement"],
                      "source": [new_product.COMPLEMENT, new_product.DISCOVERY]})
    t = sim_programs.terms(v, {"view_rate": 0.5, "discovery_trial": 0.04})
    assert t.loc[0, "trial"] == 0 and t.loc[1, "trial"] > 0


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_engine_launches_one_sku_voucher_per_member(world, tmp_path):
    ds, lines, info = world
    cfg = copy.deepcopy(CMP)
    cfg["new_product"]["max_due_ratio"] = 99.0
    cfg["new_product"]["min_due_ratio"] = 0.0
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "nba": {**GOV["nba"], "enabled": False}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), cfg, gov, b"np-test")
    r = eng.step(ds, lines, info, "2026-04-06")
    assert r["action"] == "LAUNCH", r
    a = eng.state["active"]
    assert a["category"] == new_product.CATEGORY and not a.get("ladder")
    run = Path(a["plan_dir"])
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv", dtype={"account_id": str, "sku": str})
    assert len(pay) and pay["sku"].notna().all() and (pay["discount_pct"] > 0).all()
    assert set(pay["source"]) <= {new_product.COMPLEMENT, new_product.DISCOVERY}
    t0 = pd.Timestamp("2026-04-06")
    bought = lines[(lines["ts"] < t0) & (lines["ts"] >= t0 - pd.Timedelta(days=365)) & (lines["qty"] > 0)]
    have = set(bought["account_id"].astype(str) + "|" + bought["category"].astype(str))
    assert not (set(pay["account_id"] + "|" + pay["category"]) & have)
    mp = pd.read_csv(run / "id_mapping_RESTRICTED.csv", dtype=str)
    assert mp["segment"].map(new_product.source_of).isin([new_product.COMPLEMENT, new_product.DISCOVERY]).all()
    assert set(pay["sku"]) <= set(a["cfg"]["offer"]["skus"])
