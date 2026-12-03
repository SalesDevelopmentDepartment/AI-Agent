import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application import supplier_planning
from hp.application.decision_engine import DecisionEngine
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
SUP = json.loads((ROOT / "config/supplier_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False}
AS_OF = pd.Timestamp("2026-06-01")


def _cfg(category, funded, discount=15):
    promo = {"promo_id": "SP-1", "supplier": "PT Contoh", "category": category, "discount_pct": discount,
             "funded_share": funded, "valid_from": "2026-05-01", "valid_to": "2026-06-30"}
    return {**SUP, "supplier": {"promos": [promo]}}


def test_active_promos_filter_by_date():
    promos = [{"valid_from": "2026-05-01", "valid_to": "2026-05-31"}, {"valid_from": "2026-06-01", "valid_to": "2026-06-30"}]
    assert supplier_planning.active_promos(promos, AS_OF) == [promos[1]]


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=2500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_no_promo_data_means_no_go(data):
    ds, lines, _ = data
    p = supplier_planning.plan_cycle(ds, lines, SUP, LOOSE, AS_OF, b"sup", {}, [])
    assert p["status"] == "NO_GO" and "pendanaan" in p["reasons"][0]


def test_funding_lowers_retailer_cost(data):
    ds, lines, _ = data
    cat = lines.groupby("category")["contribution"].sum().idxmax()
    own = pd.DataFrame(supplier_planning.plan_cycle(ds, lines, _cfg(cat, 0.0), LOOSE, AS_OF, b"sup", {}, [])["candidates"])
    funded = pd.DataFrame(supplier_planning.plan_cycle(ds, lines, _cfg(cat, 0.8), LOOSE, AS_OF, b"sup", {}, [])["candidates"])
    assert funded.loc[0, "margin_after_discount"] > own.loc[0, "margin_after_discount"]
    if "face_value" in own and own.loc[0, "face_value"] == own.loc[0, "face_value"]:
        assert funded.loc[0, "face_value"] < own.loc[0, "face_value"]


def test_launch_marks_supplier_offer(data, tmp_path):
    ds, lines, info = data
    cat = lines.groupby("category")["contribution"].sum().idxmax()
    e = DecisionEngine(FileEngineStorage(tmp_path / "sup"), copy.deepcopy(_cfg(cat, 0.8, 5)), LOOSE, b"sup")
    r = e.step(ds, lines, info, AS_OF)
    assert r["action"] == "LAUNCH", r
    run = Path(e.state["active"]["plan_dir"])
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv")
    assert (pay["supplier"] == "PT Contoh").all() and (pay["supplier_promo_id"] == "SP-1").all()
    assert "didanai supplier" in (run / "management__summary.md").read_text(encoding="utf-8")


def test_supplier_report_lists_tested_and_untested_promos(tmp_path):
    import pandas as pd
    from hp.application import supplier_report
    from hp.application.engine.context import OUTCOME_FILE
    pd.DataFrame({"z_offer": [1, 1, 0]}).to_csv(tmp_path / OUTCOME_FILE, index=False)
    state = {"registry": [{"experiment_id": "SUP-1", "category": "coffee", "status": "produksi",
                           "result": {"decision": "SCALE_UP_CONTROLLED", "est": 1500.0, "ci": [200.0, 2800.0]},
                           "learning": {"supplier": "ABC", "promo_id": "P1", "funded_share": 0.5,
                                        "face_value_max": 10000.0, "outcomes_run": str(tmp_path)}}]}
    promos = [{"supplier": "ABC", "promo_id": "P1", "category": "coffee", "funded_share": 0.5},
              {"supplier": "XYZ", "promo_id": "P2", "category": "tea", "funded_share": 0.3}]
    df = supplier_report.performance(state, promos)
    assert len(df) == 2 and df.loc[df["promo_id"] == "P1", "max_supplier_funding"].iloc[0] == 10000.0
    md = supplier_report.report(df)
    assert "ABC" in md and "belum diuji" in md and "lanjut ke produksi" in md
