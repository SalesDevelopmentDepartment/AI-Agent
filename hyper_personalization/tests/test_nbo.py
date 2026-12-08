import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import ledger_service, nbo_service
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import nbo_gate
from hp.domain.contact import nba, nbo
from hp.domain.ledger import value
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage

ROOT = Path(__file__).resolve().parents[1]
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
CMP = json.loads((ROOT / "config/complement_config.json").read_text(encoding="utf-8"))
SECRET = b"test-secret"
T0 = "2026-04-06"


def _table(rows):
    return pd.DataFrame(rows, columns=["program", "segment", "value", "se"])


def test_policy_picks_best_or_no_action():
    t = _table([("promotion", "A", 5000.0, 500.0), ("complement", "A", 1000.0, 500.0),
                ("promotion", "B", -800.0, 300.0), ("complement", "B", -100.0, 300.0)])
    w = nbo.policy(t, ["promotion", "complement"], 0.2)
    assert w["A"]["promotion"] == pytest.approx(0.9) and w["A"]["complement"] == pytest.approx(0.1)
    assert w["B"][nbo.NONE] == pytest.approx(0.8) and w["B"]["promotion"] == pytest.approx(0.1)
    w = nbo.policy(t, ["promotion", "complement"], 0.2, allow_none=False)
    assert nbo.NONE not in w["B"] and w["B"]["promotion"] == pytest.approx(0.5)


def test_value_compares_policy_with_current_allocation():
    t = _table([("promotion", "A", 5000.0, 500.0), ("complement", "A", -3000.0, 500.0)])
    w = nbo.policy(t, ["promotion", "complement"], 0.2)
    v = nbo.value(t, w, {"promotion": 0.5, "complement": 0.5}, pd.Series({"A": 1000}))
    assert v["value_logged"] == pytest.approx(1000.0) and v["value_policy"] == pytest.approx(4200.0)
    assert v["lower"] > 0
    assert not nbo.value(t, w, {}, pd.Series({"Z": 5}))["available"]


def _experiments(hetero: bool, programs=("promotion", "complement"), n=6000, seed=3):
    rng = np.random.default_rng(seed)
    seg = rng.choice(["At Risk", "Loyal"], n)
    prog = rng.choice(list(programs), n)
    z = rng.integers(0, 2, n)
    x = rng.gamma(2.0, 50000, n)
    good = ((prog == "promotion") & (seg == "At Risk")) | ((prog == "complement") & (seg == "Loyal"))
    lift = np.where(good, 25000.0, -8000.0) if hetero else np.full(n, 300.0)
    y = 0.8 * x + rng.normal(0, 20000, n) + z * lift
    return pd.DataFrame({"account_pid": [f"p{i}" for i in range(n)], "z_offer": z, "x": x, "y": y, "k": z * 500.0,
                         "program": prog, "segment": seg, "stage": "matang", "experiment_id": "E1",
                         "discount_pct": np.nan, "propensity": 0.5})


@pytest.fixture
def sizes(monkeypatch):
    monkeypatch.setattr(nbo_service, "sizes", lambda lines, as_of, gov, kind: pd.Series(
        {"At Risk": 500, "Loyal": 500} if kind == "rfm" else {"matang": 1000}))


def test_nbo_wakes_only_with_evidence_from_enough_engines(monkeypatch, sizes):
    monkeypatch.setattr(nbo_service.learning_service, "collect", lambda *a, **k: _experiments(True))
    res = nbo_service.decide([], None, T0, GOV)
    assert res["active"] and res["segmentation"] == "rfm"
    assert res["weights"]["At Risk"]["promotion"] > 0.8 and res["weights"]["Loyal"]["complement"] > 0.8
    md = nbo_service.summary_lines(res)
    assert any("Aktif" in x for x in md) and any("diacak" in x for x in md)
    monkeypatch.setattr(nbo_service.learning_service, "collect", lambda *a, **k: _experiments(False))
    assert not nbo_service.decide([], None, T0, GOV)["active"]
    monkeypatch.setattr(nbo_service.learning_service, "collect", lambda *a, **k: _experiments(True, ("promotion",)))
    r = nbo_service.decide([], None, T0, GOV)
    assert not r["active"] and "syarat 2" in r["reason"]
    monkeypatch.setattr(nbo_service.learning_service, "collect", lambda *a, **k: _experiments(True).iloc[:0])
    r = nbo_service.decide([], None, T0, GOV)
    assert not r["active"] and "belum ada eksperimen" in r["reason"]
    assert not nbo_service.decide([], None, T0, {**GOV, "nbo": {"enabled": False}})["active"]


def test_no_action_members_are_excluded_with_their_own_reason():
    ids = [f"m{i}" for i in range(400)]
    elig = pd.DataFrame({"account_id": ids, "eligible": True, "ineligible_reason": ""})
    r = {"period_days": 91, "weights": {"promotion": 0.5, "complement": 0.5},
         "segment_weights": {"X": {"promotion": 0.1, "complement": 0.1, nba.NONE: 0.8}}}
    out = nba.apply(elig, "promotion", SECRET, T0, r, ["promotion", "complement"], pd.Series(["X"] * 400))
    share = (out["ineligible_reason"] == nba.NO_ACTION).mean()
    assert 0.7 < share < 0.9 and out["eligible"].mean() < 0.2


def test_gate_records_state_and_switches_nba_plan(tmp_path, monkeypatch, sizes):
    eng = DecisionEngine(FileEngineStorage(tmp_path), CMP, GOV, b"np-test")
    st = nbo_gate.check(eng.ctx, None, T0)
    assert not st["active"] and st["checked"] == T0
    base = {"programs": ["complement", "promotion"], "weights": {"promotion": 0.5, "complement": 0.5}, "mode": "queue"}
    assert nbo_gate.plan(eng.ctx, base) is None
    monkeypatch.setattr(nbo_service.learning_service, "collect", lambda *a, **k: _experiments(True))
    st = nbo_gate.check(eng.ctx, None, "2026-04-07")
    assert st["active"] and st["segmentation"] == "rfm" and st["checked"] == "2026-04-07"
    p = nbo_gate.plan(eng.ctx, base)
    assert p["mode"] == "nbo" and not nba.is_queue(p) and p["segment_weights"]["Loyal"]["complement"] > 0.8


class _Store:
    def __init__(self, state):
        self.state = state

    def load_state(self):
        return self.state


def test_ledger_separates_evidence_tiers_and_avoids_double_counting(tmp_path):
    reg = [{"experiment_id": "A", "status": "produksi", "result": {"decision": "SCALE_UP_CONTROLLED", "est": 900.0},
            "evaluation": {"projection": {"conservative_rp": 1e8, "estimate_rp": 2e8, "optimistic_rp": 3e8}}},
           {"experiment_id": "B", "status": "tidak dilanjutkan", "result": {"decision": "NO_GO", "est": -50.0}},
           {"experiment_id": "C", "status": "eksperimen"}]
    stores = [_Store({"program": "promotion", "registry": reg}), _Store({"program": "complement", "registry": []})]
    cross = {"available": True,
             "total": {"days": 73, "incremental_total": {"est": 1e8, "ci": [4e7, 1.6e8]}},
             "engines": {"promotion": {"incremental_total": {"est": 8e7, "ci": [2e7, 1.4e8]}},
                         "complement": {"incremental_total": {"est": 3e7, "ci": [0.0, 6e7]}}}}
    fin = tmp_path / "fin.json"
    fin.write_text(json.dumps({"validated": [{"program": "promotion", "validated_rp": 5e7}]}), encoding="utf-8")
    gov = {"ledger": {"finance_file": str(fin), "program_cost_rp_per_year": {"promotion": 1e8}}}
    res = ledger_service.build(stores, cross, gov)
    prm = res["engines"][0]
    assert prm["experiments"]["done"] == 2 and prm["experiments"]["scaled"] == 1 and prm["experiments"]["running"] == 1
    assert prm["run_rate"]["est"] == pytest.approx(4e8) and prm["finance_rp"] == 5e7
    assert res["total"]["run_rate"]["est"] == pytest.approx(5e8) and res["total"]["overlap_rp"] == pytest.approx(1e7)
    assert res["total"]["net"]["est"] == pytest.approx(4e8) and res["total"]["net"]["cost_set"]
    md = ledger_service.lines(res)
    assert any("tanpa hitung ganda" in x for x in md) and any("tumpang tindih" in x for x in md)
    empty = ledger_service.lines(ledger_service.build(stores, {"available": False}, {}))
    assert any("Belum ada kebijakan produksi" in x for x in empty) and any("Finance" in x for x in empty)
    assert value.net_value(None, 5.0) is None


def test_ledger_view_serves_rows_and_nbo_state(monkeypatch, tmp_path):
    from hp.interfaces.web import ledger_view
    store = _Store({"program": "promotion", "registry": []})
    monkeypatch.setattr(ledger_view, "storages", lambda d: [store])
    monkeypatch.setattr(ledger_view.portfolio_service, "cross_engine", lambda *a: {"available": False})
    monkeypatch.setattr(ledger_view.nbo_service, "decide", lambda *a: {"active": False, "reason": "belum ada"})
    d = ledger_view.view(tmp_path, None, T0, SECRET, {})
    assert d["engines"][0]["code"] == "PRM" and d["total"]["production"] is None
    assert d["nbo"] == {"active": False, "reason": "belum ada"} and d["nbo_weights"] == []
