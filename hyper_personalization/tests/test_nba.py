import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application.decision_engine import DecisionEngine
from hp.domain.contact import nba
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
load = lambda n: json.loads((ROOT / "config" / n).read_text(encoding="utf-8"))
BASE, CMP, DSC, GOV = load("pilot_config.json"), load("complement_config.json"), load("discovery_config.json"), \
    load("governance.json")
CMP["offer"].update({"unit": "category", "category": "coffee"})
CMP["windows"]["post_days"] = None
R = {**nba.rules(GOV), "mode": "weighted"}
AS_OF = pd.Timestamp("2026-06-01")


def test_allocation_is_stable_within_period_and_follows_weights():
    ids = [f"M{i}" for i in range(20000)]
    progs = ["promotion", "complement", "discovery", "bundle", "winback"]
    a = nba.allocate(ids, b"nba", AS_OF, R, progs)
    b = nba.allocate(ids, b"nba", AS_OF + pd.Timedelta(days=1), R, progs)
    c = nba.allocate(ids, b"nba", AS_OF + pd.Timedelta(days=R["period_days"] * 2), R, progs)
    assert (a["program"] == b["program"]).all() and (a["program"] != c["program"]).any()
    share = a["program"].value_counts(normalize=True)
    expected = nba.shares(R["weights"], progs)
    assert set(share.index) == set(expected) and "winback" not in share.index
    assert all(abs(share[p] - v) < 0.02 for p, v in expected.items())
    assert a.loc[a["program"] == "promotion", "propensity"].eq(expected["promotion"]).all()


def test_shares_renormalise_to_running_programs_and_apply_blocks_others():
    two = nba.shares(R["weights"], ["promotion", "complement"])
    assert sum(two.values()) == pytest.approx(1.0) and two["promotion"] > two["complement"]
    elig = pd.DataFrame({"account_id": [f"M{i}" for i in range(1000)], "eligible": True, "ineligible_reason": ""})
    out = nba.apply(elig, "complement", b"nba", AS_OF, R, ["promotion", "complement"])
    kept = out["eligible"].mean()
    assert abs(kept - two["complement"]) < 0.06 and (out.loc[~out["eligible"], "ineligible_reason"] == nba.OTHER_ACTION).all()
    assert nba.apply(elig, "promotion", b"nba", AS_OF, R, ["promotion"]).equals(elig)
    assert nba.apply(elig, "winback", b"nba", AS_OF, R, ["promotion", "winback"]).equals(elig)


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_engines_share_active_members_without_slots(data, tmp_path):
    ds, lines, info = data
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False, "max_candidate_categories": 4,
           "complement": {**GOV["complement"], "min_lift": 0.0, "max_pairs": 3},
           "nba": {**GOV["nba"], "mode": "weighted", "weights": {"promotion": 0.5, "complement": 0.5}}}
    progs = ("promotion", "complement")
    st = {"prm": FileEngineStorage(tmp_path / "prm"), "cmp": FileEngineStorage(tmp_path / "cmp")}
    cfgs = {"prm": BASE, "cmp": CMP}
    ids = {}
    for k in ("prm", "cmp"):
        e = DecisionEngine(st[k], copy.deepcopy(cfgs[k]), gov, b"nba",
                           peers=tuple(v for j, v in st.items() if j != k), programs=progs)
        r = e.step(ds, lines, info, AS_OF)
        assert r["action"] == "LAUNCH", (k, r)
        run = Path(e.state["active"]["plan_dir"])
        ids[k] = set(pd.read_csv(run / "id_mapping_RESTRICTED.csv", dtype=str)["account_id"])
        alloc = json.loads((run / "nba_allocation.json").read_text(encoding="utf-8"))
        assert alloc["propensity"] == pytest.approx(0.5) and alloc["programs"] == sorted(progs)
        assert e.state["program"] == ("promotion" if k == "prm" else "complement")
    assert not ids["prm"] & ids["cmp"]
    a = nba.allocate(sorted(ids["prm"] | ids["cmp"]), b"nba", AS_OF, nba.rules(gov), progs).set_index("account_id")
    assert (a.loc[sorted(ids["prm"]), "program"] == "promotion").all()
    assert (a.loc[sorted(ids["cmp"]), "program"] == "complement").all()


def test_queue_fraction_takes_only_what_the_test_needs():
    assert nba.queue_fraction(2.4, 1.0, 10000, 1.2) == pytest.approx(0.25)
    assert nba.queue_fraction(1.1, 1.0, 10000, 1.2) == 1.0 and nba.queue_fraction(0.0, 1.0, 100) == 1.0
    assert nba.queue_fraction(50.0, 1.0, 1000, 1.2) == pytest.approx(0.05)
    ids = [f"M{i}" for i in range(20000)]
    rest = nba.spare(ids, b"q", "promotion|coffee", 0.3)
    assert abs((~rest).mean() - 0.3) < 0.02 and (rest == nba.spare(ids, b"q", "promotion|coffee", 0.3)).all()
    elig = pd.DataFrame({"account_id": ids[:100], "eligible": True, "ineligible_reason": ""})
    assert nba.apply(elig, "complement", b"q", AS_OF, {**R, "mode": nba.QUEUE}, ["promotion", "complement"]).equals(elig)


def test_queue_mode_lets_first_engine_take_a_powered_share_and_leaves_the_rest(data, tmp_path):
    ds, lines, info = data
    gov = {**GOV, "min_plausible_effect_to_mde": 0.2, "upper_bound_gate": False, "max_candidate_categories": 4,
           "complement": {**GOV["complement"], "min_lift": 0.0, "max_pairs": 3},
           "nba": {**GOV["nba"], "mode": nba.QUEUE}}
    progs = ("promotion", "complement")
    st = {"prm": FileEngineStorage(tmp_path / "prm"), "cmp": FileEngineStorage(tmp_path / "cmp")}
    cfgs = {"prm": BASE, "cmp": CMP}
    ids, plans = {}, {}
    for k in ("prm", "cmp"):
        e = DecisionEngine(st[k], copy.deepcopy(cfgs[k]), gov, b"nba",
                           peers=tuple(v for j, v in st.items() if j != k), programs=progs)
        r = e.step(ds, lines, info, AS_OF)
        assert r["action"] == "LAUNCH", (k, r)
        run = Path(e.state["active"]["plan_dir"])
        ids[k] = set(pd.read_csv(run / "id_mapping_RESTRICTED.csv", dtype=str)["account_id"])
        plans[k] = json.loads((run / "nba_allocation.json").read_text(encoding="utf-8"))
        assert plans[k]["mode"] == nba.QUEUE
    assert not ids["prm"] & ids["cmp"]
    frac = plans["prm"]["queue_fraction"]
    assert frac is not None and 0 < frac < 1
