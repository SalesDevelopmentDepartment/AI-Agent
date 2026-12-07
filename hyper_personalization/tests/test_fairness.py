import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import fairness_service
from hp.application.decision_engine import DecisionEngine
from hp.domain.fairness.metrics import access_table, flag_disparities
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}
SECRET = b"fairness-test"
TH = {"min_access_ratio": 0.8, "min_group_size": 100}


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _frame(groups):
    rows = []
    for g, n, n_rec in groups:
        rows += [{"grp": g, "eligible": True, "recipient": i < n_rec, "discount_pct": 5.0, "face_value": 10000.0}
                 for i in range(n)]
    return pd.DataFrame(rows)


def test_large_group_with_low_access_is_flagged():
    t = access_table(_frame([("A", 1000, 300), ("B", 1000, 100)]), "grp")
    f = flag_disparities(t, 0.2, 0.8, 100).set_index("group")
    assert bool(f.loc["B", "flagged"]) and not bool(f.loc["A", "flagged"])


def test_small_or_noisy_groups_are_not_flagged():
    t = access_table(_frame([("A", 2000, 600), ("kecil", 40, 2), ("tipis", 150, 34)]), "grp")
    f = flag_disparities(t, 0.3, 0.8, 100).set_index("group")
    assert not f["flagged"].any()


def _attrs(n_a, n_b):
    return pd.DataFrame({"account_id": [f"a{i}" for i in range(n_a)] + [f"b{i}" for i in range(n_b)],
                         "region": ["BALI"] * n_a + ["LOMBOK"] * n_b})


def test_low_coverage_is_reported_separately_and_not_called_unfair():
    attrs = _attrs(1000, 1000)
    eligible = [f"a{i}" for i in range(800)] + [f"b{i}" for i in range(200)]
    recipients = [f"a{i}" for i in range(0, 800, 4)] + [f"b{i}" for i in range(0, 200, 4)]
    r = fairness_service.report(attrs, eligible, recipients, 5, 10000, TH)
    t = r["table"].set_index("group")
    assert t.loc["LOMBOK", "coverage_rate"] == pytest.approx(0.2) and t.loc["BALI", "coverage_rate"] == pytest.approx(0.8)
    assert t.loc["LOMBOK", "access_rate"] == pytest.approx(0.25) and not r["flags"]
    assert r["uniform_discount_depth"]


def test_unequal_access_among_eligible_raises_warning():
    attrs = _attrs(1000, 1000)
    eligible = [f"a{i}" for i in range(1000)] + [f"b{i}" for i in range(1000)]
    recipients = [f"a{i}" for i in range(400)] + [f"b{i}" for i in range(100)]
    r = fairness_service.report(attrs, eligible, recipients, 5, 10000, TH)
    assert len(r["flags"]) == 1 and "LOMBOK" in r["flags"][0]
    assert any("Peringatan ketimpangan" in x for x in fairness_service.summary_lines(r))


def test_attributes_build_region_store_type_tenure_and_spend_tier(world):
    ds, lines, _ = world
    from hp.application.dataset_service import account_profile
    a = fairness_service.attributes(ds["accounts"], ds["stores"], account_profile(lines, "2026-04-06"), "2026-04-06")
    assert {"region", "store_type", "tenure_band", "spend_tier"} <= set(a.columns)
    assert a["spend_tier"].nunique() == 4 and set(a["region"].dropna()) <= {"BALI", "LOMBOK"}


def test_engine_writes_fairness_report_at_launch_without_member_ids(world, tmp_path):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET)
    assert eng.step(ds, lines, info, "2026-04-06")["action"] == "LAUNCH"
    a = eng.state["active"]
    plan = Path(a["plan_dir"])
    csv = pd.read_csv(plan / "data_science__fairness.csv")
    assert {"Region", "Format toko", "Masa menjadi member", "Kuartil belanja 12 bulan"} <= set(csv["dimension"])
    assert "account_id" not in csv.columns and "access_rate" in csv.columns and "coverage_rate" in csv.columns
    assert "Akses keseluruhan" in (plan / "management__fairness.md").read_text(encoding="utf-8")
    assert a["fairness"]["uniform_discount_depth"] and 0 < a["fairness"]["overall_access_rate"] < 1
    assert any(h["event"] == "FAIRNESS_CHECK" for h in eng.state["history"])


def test_engine_checks_fairness_on_production_rollout(world, tmp_path):
    ds, lines, info = world

    def big(df):
        df = df.copy()
        df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
        return df

    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET)
    eng.step(ds, lines, info, "2026-04-06", big)
    r = eng.step(ds, lines, info, eng.state["active"]["c1_end"], big)
    if "decision" not in r:
        r = eng.step(ds, lines, info, eng.state["active"]["c2_end"], big)
    assert r["decision"] == "SCALE_UP_CONTROLLED"
    p = eng.state["production"][0]
    assert p["fairness"]["overall_access_rate"] > 0
    assert (Path(p["rollout_runs"][0]) / "management__fairness.md").exists()
