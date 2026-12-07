import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application.dataset_service import account_profile, visit_features
from hp.application.decision_engine import DecisionEngine
from hp.domain.contact import arbitration
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
WB = json.loads((ROOT / "config/winback_config.json").read_text(encoding="utf-8"))
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "wbk_ml": {"enabled": False}}
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False}
AS_OF = pd.Timestamp("2026-06-01")
R = arbitration.DEFAULTS


def test_contested_members_split_by_lapse_ratio():
    elig = pd.DataFrame({"account_id": list("abcde"), "eligible": True, "ineligible_reason": ""})
    rec = pd.Series([10, 40, 40, 55, 120])
    ratio = pd.Series([3.0, 1.0, 2.0, None, 3.0])
    prm = arbitration.apply(elig, rec, ratio, False, R).set_index("account_id")
    wb = arbitration.apply(elig, rec, ratio, True, R).set_index("account_id")
    assert list(prm["eligible"]) == [True, True, False, True, True]
    assert prm.loc["c", "ineligible_reason"] == arbitration.TO_WINBACK
    assert list(wb["eligible"]) == [True, False, True, False, True]
    assert wb.loc["b", "ineligible_reason"] == arbitration.TO_PROMOTION
    assert not (prm.loc[list("bcd"), "eligible"] & wb.loc[list("bcd"), "eligible"]).any()


def test_rules_follow_governance():
    assert arbitration.rules({})["lapse_ratio"] == 1.5
    assert arbitration.rules({"arbitration": {"enabled": False}})["enabled"] is False


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_engines_respect_arbitration_regardless_of_order(data, tmp_path):
    ds, lines, info = data
    wbs, prm = FileEngineStorage(tmp_path / "wb"), FileEngineStorage(tmp_path / "prm")
    r2 = DecisionEngine(wbs, copy.deepcopy(WB), LOOSE, b"arb", peers=(prm,)).step(ds, lines, info, AS_OF)
    r1 = DecisionEngine(prm, copy.deepcopy(BASE), LOOSE, b"arb", peers=(wbs,)).step(ds, lines, info, AS_OF)
    assert r1["action"] == "LAUNCH" and r2["action"] == "LAUNCH"
    acct = account_profile(lines, AS_OF).set_index("account_id")
    visits = visit_features(lines, AS_OF)[0].set_index("account_id")

    def members(storage):
        run = Path(storage.load_state()["active"]["plan_dir"])
        ids = pd.read_csv(run / "id_mapping_RESTRICTED.csv", dtype=str)["account_id"]
        rec, ratio = acct["recency_days"].reindex(ids), visits["overdue_ratio"].reindex(ids).fillna(0)
        return rec.between(R["min_lapse_days"], R["overlap_max_recency_days"]), ratio

    c1, ratio1 = members(prm)
    c2, ratio2 = members(wbs)
    assert (ratio1[c1.to_numpy()] < R["lapse_ratio"]).all()
    assert (ratio2[c2.to_numpy()] >= R["lapse_ratio"]).all()
