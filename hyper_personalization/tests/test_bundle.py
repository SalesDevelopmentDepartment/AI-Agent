import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application import bundle_planning
from hp.application.decision_engine import DecisionEngine
from hp.domain.bundle import policy as bundle
from hp.domain.planning import upper_bound
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BND = json.loads((ROOT / "config/bundle_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False, "max_candidate_categories": 4,
         "bundle": {**GOV["bundle"], "min_lift": 0.0, "max_pairs": 3}}
BND_LOOSE = {**BND, "eligibility": {**BND["eligibility"], "max_together_rate": 0.6}}
AS_OF = pd.Timestamp("2026-06-01")


def test_together_rate_counts_anchor_trips_with_complement():
    rows = [("a", "T1", "ROTI"), ("a", "T1", "SELAI"), ("a", "T2", "ROTI"), ("a", "T3", "SELAI"), ("b", "T4", "ROTI")]
    lines = pd.DataFrame([{"account_id": a, "txn_id": t, "category": c, "qty": 1.0, "ts": pd.Timestamp("2026-05-01")}
                          for a, t, c in rows])
    r = bundle.together_rate(lines, AS_OF, "ROTI", "SELAI").set_index("account_id")
    assert r.loc["a", "anchor_trips"] == 2 and r.loc["a", "together_rate"] == 0.5
    assert r.loc["b", "together_rate"] == 0.0


def test_eligibility_and_bundle_bound_without_new_trip():
    accounts = pd.DataFrame({"account_id": list("abcd"), "household_id": list("abcd"), "home_store_id": "S1",
                             "marketing_consent": True, "app_active": True})
    feats = pd.DataFrame({"account_id": list("abcd"), "recency_days": [5] * 4, "trips_365": [20] * 4})
    store_sku = pd.DataFrame({"store_id": ["S1"], "sku": ["X"]})
    anchor = pd.DataFrame({"account_id": list("abcd"), "days_since_last_cat": [10, 200, 10, 10], "affinity": [0.3] * 4})
    comp = pd.DataFrame({"account_id": list("abcd"), "affinity": [0.1, 0.1, 0.0, 0.1], "interval_shrunk": [20.0] * 4})
    rate = pd.DataFrame({"account_id": list("abcd"), "together_rate": [0.05, 0.05, 0.0, 0.9]})
    rules = {**BND["eligibility"], "full_gain_ratio": 2.0}
    e = bundle.eligibility(accounts, feats, store_sku, ["X"], rules, anchor, comp, rate).set_index("account_id")
    assert bool(e.loc["a", "eligible"])
    assert [e.loc[k, "ineligible_reason"] for k in "bcd"] == [bundle.NO_ANCHOR, bundle.NO_COMPLEMENT,
                                                              bundle.ALREADY_TOGETHER]
    prof = pd.DataFrame({"p0": [0.0], "ticket": [40000.0], "unit_price": [10000.0], "margin": [0.2],
                         "trip_net": [200000.0], "trip_margin": [0.25]})
    assert upper_bound.per_member(prof, 10, 2, None, new_trip=False)[0] == 6000.0


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_plan_and_launch_carry_bundle_condition(data, tmp_path):
    ds, lines, info = data
    p = bundle_planning.plan_cycle(ds, lines, BND_LOOSE, LOOSE, AS_OF, b"bnd", {}, [])
    t = pd.DataFrame(p["candidates"]).dropna(subset=["upper_bound"])
    assert len(t) and t["anchor"].notna().all() and (abs(t["plausible_effect"] - t["upper_bound"]) < 1e-6).all()
    e = DecisionEngine(FileEngineStorage(tmp_path / "bnd"), copy.deepcopy(BND_LOOSE), LOOSE, b"bnd")
    r = e.step(ds, lines, info, AS_OF)
    assert r["action"] == "LAUNCH", r
    a = e.state["active"]
    pay = pd.read_csv(Path(a["plan_dir"]) / "app_team__offer_payload_RESTRICTED.csv")
    assert (pay["bundle_with"] == a["cfg"]["bundle"]["anchor"]).all()
    assert "dibeli bersama" in (Path(a["plan_dir"]) / "management__summary.md").read_text(encoding="utf-8")
