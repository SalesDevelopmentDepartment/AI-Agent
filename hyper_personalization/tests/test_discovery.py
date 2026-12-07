import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from hp.application import discovery_planning
from hp.application.decision_engine import DecisionEngine
from hp.domain.discovery import policy as discovery
from hp.domain.discovery import similarity
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.cli import ops_commands

ROOT = Path(__file__).resolve().parents[1]
DSC = json.loads((ROOT / "config/discovery_config.json").read_text(encoding="utf-8"))
DSC_LOOSE = {**DSC, "eligibility": {**DSC["eligibility"], "max_category_share": 0.05}}
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False,
         "contact_policy": {**GOV["contact_policy"], "experiment_slots": 3}}
AS_OF = pd.Timestamp("2026-06-01")


def test_similarity_scores_members_by_related_categories():
    m = pd.DataFrame({"KOPI": [0.5, 0.5, 0.5, 0.0], "GULA": [0.5, 0.5, 0.0, 0.0], "SABUN": [0.0, 0.0, 0.5, 1.0]},
                     index=list("abcd"))
    sim = similarity.category_similarity(m)
    assert sim.loc["KOPI", "GULA"] > sim.loc["SABUN", "GULA"] and sim.loc["GULA", "GULA"] == 0.0
    s = similarity.scores(m, sim, "GULA")
    assert s["c"] > s["d"] and s.between(0, 1).all()
    assert (similarity.scores(m, sim, "TIDAK_ADA") == 0).all()


def test_eligibility_excludes_existing_buyers():
    accounts = pd.DataFrame({"account_id": list("ab"), "household_id": list("ab"), "home_store_id": "S1",
                             "marketing_consent": True, "app_active": True})
    feats = pd.DataFrame({"account_id": list("ab"), "recency_days": [5, 5], "trips_365": [20, 20]})
    store_sku = pd.DataFrame({"store_id": ["S1"], "sku": ["X"]})
    target = pd.DataFrame({"account_id": list("ab"), "affinity": [0.0, 0.1], "interval_shrunk": [30.0, 30.0]})
    e = discovery.eligibility(accounts, feats, store_sku, ["X"], DSC["eligibility"], target).set_index("account_id")
    assert bool(e.loc["a", "eligible"]) and e.loc["b", "ineligible_reason"] == discovery.ALREADY_BUYS
    f = discovery.score_frame(target, pd.Series({"a": 0.7}), 2.0).set_index("account_id")
    assert f.loc["a", "affinity"] == 0.7 and f.loc["b", "affinity"] == 0.0


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_plan_uses_upper_bound_and_engine_launches(data, tmp_path):
    ds, lines, info = data
    gov = {**LOOSE, "max_candidate_categories": 4}
    p = discovery_planning.plan_cycle(ds, lines, DSC_LOOSE, gov, AS_OF, b"dsc", {}, [])
    t = pd.DataFrame(p["candidates"]).dropna(subset=["upper_bound"])
    assert len(t) and (abs(t["plausible_effect"] - t["upper_bound"]) < 1e-6).all()
    e = DecisionEngine(FileEngineStorage(tmp_path / "dsc"), copy.deepcopy(DSC_LOOSE), gov, b"dsc")
    r = e.step(ds, lines, info, AS_OF)
    assert r["action"] == "LAUNCH", r
    run = Path(e.state["active"]["plan_dir"])
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv")
    assert (pay["category"] == e.state["active"]["category"]).all()


def test_daily_runs_discovery_step(data, tmp_path, monkeypatch):
    ds, lines, info = data
    monkeypatch.setattr(ops_commands, "load_source", lambda a: (ds, lines[lines["date"] < pd.Timestamp(a.as_of)], info))
    monkeypatch.setattr(ops_commands, "sources_for", lambda a: {})
    monkeypatch.setattr("hp.interfaces.cli.engine_commands.get_secret", lambda allow_demo=False: b"daily-dsc")
    gov = tmp_path / "governance.json"
    gov.write_text(json.dumps({**LOOSE, "retired_programs": []}), encoding="utf-8")
    a = SimpleNamespace(as_of=str(AS_OF.date()), state=str(tmp_path / "simulation"), ops=str(tmp_path / "ops"),
                        skip_sync=True, skip_refresh=True, force=False, digest=False, config="config/pilot_config.json",
                        governance=str(gov), activation="config/activation.json", assume_app_consent=True, source="pg",
                        data=None, skip_backup=True, simulate="dasar", sim_config="config/simulation.json",
                        no_winback=True, no_complement=True, no_discovery=False,
                        discovery_config="config/discovery_config.json",
                        discovery_state=str(tmp_path / "simulation_discovery"))
    ops_commands.cmd_daily(a)
    run = json.loads((tmp_path / "ops" / ops_commands.RUNS_FILE).read_text(encoding="utf-8").splitlines()[-1])
    steps = {s["step"]: s for s in run["steps"]}
    assert run["ok"] and steps["discovery"]["status"] == "ok"
