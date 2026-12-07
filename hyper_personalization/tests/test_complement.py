import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from hp.application import complement_planning
from hp.application.decision_engine import DecisionEngine
from hp.domain.complement import policy as complement
from hp.domain.complement.association import category_pairs
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.cli import ops_commands

ROOT = Path(__file__).resolve().parents[1]
CMP = json.loads((ROOT / "config/complement_config.json").read_text(encoding="utf-8"))
CMP["offer"].update({"unit": "category", "category": "coffee"})
CMP["windows"]["post_days"] = None
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False,
         "complement": {**GOV["complement"], "min_lift": 0.0},
         "contact_policy": {**GOV["contact_policy"], "experiment_slots": 3}, "nba": {**GOV["nba"], "enabled": False}}
AS_OF = pd.Timestamp("2026-06-01")


def test_pairs_find_categories_bought_together():
    rows = []
    for t in range(200):
        cats = ["ROTI", "SELAI"] if t < 60 else (["ROTI"] if t < 120 else ["SABUN"])
        rows += [{"txn_id": f"T{t}", "category": c, "account_id": "A", "qty": 1.0,
                  "ts": pd.Timestamp("2026-05-01")} for c in cats]
    p = category_pairs(pd.DataFrame(rows), AS_OF, min_support=0.1, min_lift=1.2)
    top = p.iloc[0]
    assert {top["anchor"], top["complement"]} == {"ROTI", "SELAI"} and top["lift"] > 1.5
    assert not ((p["anchor"] == "SABUN") | (p["complement"] == "SABUN")).any()


def test_eligibility_requires_recent_anchor_and_low_complement_share():
    accounts = pd.DataFrame({"account_id": list("abc"), "household_id": list("abc"), "home_store_id": "S1",
                             "marketing_consent": True, "app_active": True})
    feats = pd.DataFrame({"account_id": list("abc"), "recency_days": [5, 5, 5], "trips_365": [20, 20, 20]})
    store_sku = pd.DataFrame({"store_id": ["S1"], "sku": ["X"]})
    anchor = pd.DataFrame({"account_id": list("abc"), "days_since_last_cat": [10, 200, 10], "affinity": [0.3, 0.3, 0.3]})
    comp = pd.DataFrame({"account_id": list("abc"), "affinity": [0.0, 0.0, 0.2], "interval_shrunk": [20.0] * 3})
    rules = {**CMP["eligibility"], "full_gain_ratio": 2.0}
    e = complement.eligibility(accounts, feats, store_sku, ["X"], rules, anchor, comp).set_index("account_id")
    assert bool(e.loc["a", "eligible"])
    assert e.loc["b", "ineligible_reason"] == complement.NO_ANCHOR
    assert e.loc["c", "ineligible_reason"] == complement.ALREADY_BUYS
    s = complement.score_frame(anchor, comp, rules).set_index("account_id")
    assert s.loc["a", "affinity"] == pytest.approx(0.3) and s.loc["c", "affinity"] == 0.0


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_plan_uses_upper_bound_as_plausible_effect(data):
    ds, lines, _ = data
    p = complement_planning.plan_cycle(ds, lines, CMP, {**LOOSE, "upper_bound_gate": True}, AS_OF, b"cmp", {}, [])
    t = pd.DataFrame(p["candidates"]).dropna(subset=["upper_bound"])
    assert len(t) and t["anchor"].notna().all()
    assert (abs(t["plausible_effect"] - t["upper_bound"]) < 1e-6).all()


def test_engines_launch_in_separate_slots(data, tmp_path):
    ds, lines, info = data
    st = {k: FileEngineStorage(tmp_path / k) for k in ("prm", "cmp")}
    cfgs = {"prm": BASE, "cmp": CMP}
    ids, slots = {}, set()
    for k in ("prm", "cmp"):
        e = DecisionEngine(st[k], copy.deepcopy(cfgs[k]), LOOSE, b"cmp", peers=tuple(v for j, v in st.items() if j != k))
        r = e.step(ds, lines, info, AS_OF)
        assert r["action"] == "LAUNCH", (k, r)
        a = e.state["active"]
        slots.add(a["slot"])
        ids[k] = set(pd.read_csv(Path(a["plan_dir"]) / "id_mapping_RESTRICTED.csv", dtype=str)["account_id"])
    assert len(slots) == 2 and not ids["prm"] & ids["cmp"]
    run = Path(st["cmp"].load_state()["active"]["plan_dir"])
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv")
    assert (pay["category"] == st["cmp"].load_state()["active"]["category"]).all()


def test_daily_runs_complement_step(data, tmp_path, monkeypatch):
    ds, lines, info = data
    monkeypatch.setattr(ops_commands, "load_source", lambda a: (ds, lines[lines["date"] < pd.Timestamp(a.as_of)], info))
    monkeypatch.setattr(ops_commands, "sources_for", lambda a: {})
    monkeypatch.setattr("hp.interfaces.cli.engine_commands.get_secret", lambda allow_demo=False: b"daily-cmp")
    gov = tmp_path / "governance.json"
    gov.write_text(json.dumps(LOOSE), encoding="utf-8")
    a = SimpleNamespace(as_of=str(AS_OF.date()), sim_world=str(tmp_path / "sim_world"),
                        state=str(tmp_path / "simulation"), ops=str(tmp_path / "ops"),
                        skip_sync=True, skip_refresh=True, force=False, digest=False, config="config/pilot_config.json",
                        governance=str(gov), activation="config/activation.json", assume_app_consent=True, source="pg",
                        data=None, skip_backup=True, simulate="dasar", sim_config="config/simulation.json",
                        no_winback=True, no_complement=False, complement_config="config/complement_config.json",
                        complement_state=str(tmp_path / "simulation_complement"))
    ops_commands.cmd_daily(a)
    run = json.loads((tmp_path / "ops" / ops_commands.RUNS_FILE).read_text(encoding="utf-8").splitlines()[-1])
    steps = {s["step"]: s for s in run["steps"]}
    assert run["ok"] and steps["complement"]["status"] == "ok" and "winback" not in steps
    assert set(ops_commands._engine_mirrors(a)) == {ops_commands.SIM_MIRROR, ops_commands.WORLD_MIRROR,
                                                    "simulation_complement"}
