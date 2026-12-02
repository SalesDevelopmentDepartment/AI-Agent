import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application import planning_service, proof_service
from hp.application.reports import proof_report
from hp.domain.planning import upper_bound
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
AS_OF = pd.Timestamp("2026-06-01")


def test_per_member_bound_is_one_extra_trip_minus_discount():
    prof = pd.DataFrame({"p0": [0.0, 0.5, 1.0], "ticket": [40000.0] * 3, "unit_price": [10000.0] * 3,
                         "margin": [0.2] * 3, "trip_net": [200000.0] * 3, "trip_margin": [0.25] * 3})
    ub = upper_bound.per_member(prof, 10, 2, None)
    assert list(ub) == [48000.0, 24000.0, 0.0]
    assert upper_bound.per_member(prof, 10, 2, 1000)[0] == 49000.0


def test_gate_caps_plausible_effect_only_when_enabled():
    assert upper_bound.gate(50000.0, 2000.0, True) == (2000.0, True)
    assert upper_bound.gate(1000.0, 2000.0, True) == (1000.0, False)
    assert upper_bound.gate(50000.0, 2000.0, False) == (50000.0, False)


def test_gate_verdict_reports_blocked_choice_and_alternative():
    cand = pd.DataFrame({"category": ["FRUIT", "COFFEE"], "discount_pct": [5, 5], "status": ["layak", "layak"],
                         "upper_bound": [900.0, 70000.0], "upper_bound_ratio": [0.02, 1.2],
                         "MDE_theta_H": [60000.0, 58000.0], "detectability_ratio": [3.0, 1.5]})
    plan = {"category": "FRUIT", "cfg": {"offer": {"discount_pct": 5}}, "candidates": cand}
    g = proof_service.gate_verdict(plan, {"min_plausible_effect_to_mde": 1.0})
    assert not g["pass"] and g["alternative"] == "COFFEE" and g["upper_bound"] == 900.0
    res = {"starts": [{"status": "GO", "gate": g}, {"status": "NO_GO"}]}
    text = " ".join(proof_report.gate_summary(res))
    assert "1 dari 1" in text and "COFFEE" in text
    assert proof_report._gate_cell({"gate": g}) == "ditolak (0.02x MDE)"


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=2500, seed=5)
    lines, _ = prepare_lines(ds["lines"], ds["products"])
    return ds, lines


def test_planner_records_bound_and_caps_with_gate(data):
    ds, lines = data
    on = {**GOV, "min_plausible_effect_to_mde": 0.0, "max_candidate_categories": 3, "upper_bound_gate": True}
    rows = pd.DataFrame(planning_service.plan_cycle(ds, lines, BASE, on, AS_OF, b"ub", {}, [])["candidates"])
    ev = rows.dropna(subset=["upper_bound"])
    assert len(ev) and (ev["plausible_effect"] <= ev["upper_bound"] + 1e-6).all()
    assert ev["upper_bound_gate"].all()
    off = {**on, "upper_bound_gate": False}
    rows_off = pd.DataFrame(planning_service.plan_cycle(ds, lines, BASE, off, AS_OF, b"ub", {}, [])["candidates"])
    ev_off = rows_off.dropna(subset=["upper_bound"])
    lift = ev_off["assumed_lift"] * ev_off["category_contribution_s1"]
    assert (abs(ev_off["plausible_effect"] - lift) < 1e-6).all()
