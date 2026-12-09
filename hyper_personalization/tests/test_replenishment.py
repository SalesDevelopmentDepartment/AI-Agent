import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application import replenishment_planning
from hp.application.decision_engine import DecisionEngine
from hp.domain.replenishment import policy as replenishment
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
RPL = json.loads((ROOT / "config/replenishment_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False, "max_candidate_categories": 4}
AS_OF = pd.Timestamp("2026-06-01")


def test_regular_buyers_rule():
    elig = pd.DataFrame({"account_id": list("ab"), "eligible": True, "ineligible_reason": ""})
    catf = pd.DataFrame({"account_id": list("ab"), "n_cat_purchase_days": [6, 2]})
    out = replenishment.regular_buyers(elig, catf, RPL["eligibility"]).set_index("account_id")
    assert bool(out.loc["a", "eligible"]) and out.loc["b", "ineligible_reason"] == replenishment.NOT_REGULAR


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=2500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_plan_is_reminder_without_discount(data):
    ds, lines, _ = data
    p = replenishment_planning.plan_cycle(ds, lines, RPL, LOOSE, AS_OF, b"rpl", {}, [])
    t = pd.DataFrame(p["candidates"]).dropna(subset=["upper_bound"])
    assert len(t) and (t["discount_pct"] == 0).all() and (t["face_value"] == 0).all()
    assert (abs(t["plausible_effect"] - t["upper_bound"]) < 1e-6).all() and (t["upper_bound"] > 0).all()


def test_launch_writes_reminder_payload(data, tmp_path):
    ds, lines, info = data
    e = DecisionEngine(FileEngineStorage(tmp_path / "rpl"), copy.deepcopy(RPL), LOOSE, b"rpl")
    r = e.step(ds, lines, info, AS_OF)
    assert r["action"] == "LAUNCH", r
    run = Path(e.state["active"]["plan_dir"])
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv")
    assert (pay["discount_pct"] == 0).all() and set(pay["channel"]) <= {"in_app_notification", "push", "pos_voucher"}
    assert "Pengingat beli ulang" in (run / "management__summary.md").read_text(encoding="utf-8")
    fin = json.loads((run / "finance__exposure.json").read_text(encoding="utf-8"))
    assert fin["max_discount_liability_rp"] == 0
