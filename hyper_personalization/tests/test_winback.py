import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from hp.application import proof_service, winback_planning
from hp.application.reports import proof_report
from hp.application.dataset_service import build_targeting, offer_skus
from hp.application.decision_engine import DecisionEngine
from hp.application.guardrail_service import monitor
from hp.domain.customer import features
from hp.domain.sales.transactions import prepare_lines
from hp.domain.simulation import members
from hp.domain.winback import policy as winback
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.simulation import files
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.cli import ops_commands

ROOT = Path(__file__).resolve().parents[1]
WB = json.loads((ROOT / "config/winback_config.json").read_text(encoding="utf-8"))
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "wbk_ml": {"enabled": False}}
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0}
AS_OF = pd.Timestamp("2026-06-01")


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_eligibility_keeps_only_lapsing_members():
    accounts = pd.DataFrame({"account_id": ["a", "b", "c", "d"], "household_id": ["a", "b", "c", "d"],
                             "home_store_id": "S1", "marketing_consent": True, "app_active": True})
    feats = pd.DataFrame({"account_id": ["a", "b", "c", "d"], "recency_days": [5, 45, 400, 60],
                          "trips_365": [20, 12, 6, 1]})
    store_sku = pd.DataFrame({"store_id": ["S1"], "sku": ["X"]})
    e = winback.eligibility(accounts, feats, store_sku, WB["eligibility"]).set_index("account_id")
    assert e.loc["a", "ineligible_reason"] == winback.STILL_ACTIVE
    assert bool(e.loc["b", "eligible"])
    assert e.loc["c", "ineligible_reason"] == "inactive_recently"
    assert e.loc["d", "ineligible_reason"] == "too_few_trips_365"


def test_value_weight_ranks_by_contribution():
    w = winback.value_weight(pd.DataFrame({"account_id": ["a", "b", "c"], "contribution_365": [100.0, 0.0, -50.0]}))
    assert list(w["value_weight"]) == [1.0, 0.0, 0.0]


def test_targeting_selects_overdue_valuable_members(data):
    ds, lines, _ = data
    cfg = copy.deepcopy(WB)
    cfg["eligibility"]["global_holdout_share"] = None
    scored, meta = build_targeting(ds, lines, cfg, AS_OF, b"wb")
    e = scored[scored["eligible"]]
    assert meta["n_eligible"] == len(e) > 0
    acct = features.account_features(lines, AS_OF).set_index("account_id")
    rec = acct["recency_days"].reindex(e["account_id"])
    assert rec.between(WB["eligibility"]["min_lapse_days"], WB["eligibility"]["max_lapse_days"]).all()
    s1 = e[e["s_flag"] == 1]
    assert len(s1) and (s1["overdue_ratio"] >= WB["targeting"]["overdue_gain"]["ramp_start"]).all()
    assert offer_skus(ds, cfg) == []


def test_guardrail_skips_stockout_without_test_skus():
    r = monitor(assignment=pd.DataFrame(columns=["account_id", "z_offer"]), test_skus=[], start="2026-01-01",
                as_of="2026-01-10", thresholds={}, inventory=None, feedback=None)
    assert r["not_applicable"] == ["stockout"] and "stockout" not in r["unmonitored"]


def test_plan_and_engines_share_contact_locks(data, tmp_path):
    ds, lines, info = data
    p = winback_planning.plan_cycle(ds, lines, WB, LOOSE, AS_OF, b"wb", {}, [])
    assert p["status"] == "GO" and p["category"] == winback.ALL_CATEGORY
    assert p["face_value_max"] <= GOV["winback"]["max_discount_rp"]
    prm, wbs = FileEngineStorage(tmp_path / "prm"), FileEngineStorage(tmp_path / "wb")
    r1 = DecisionEngine(prm, copy.deepcopy(BASE), LOOSE, b"wb", peers=(wbs,)).step(ds, lines, info, AS_OF)
    e2 = DecisionEngine(wbs, copy.deepcopy(WB), LOOSE, b"wb", peers=(prm,))
    r2 = e2.step(ds, lines, info, AS_OF)
    assert r1["action"] == "LAUNCH" and r2["action"] == "LAUNCH"
    m1 = pd.read_csv(Path(prm.load_state()["active"]["plan_dir"]) / "id_mapping_RESTRICTED.csv", dtype=str)
    run = Path(e2.state["active"]["plan_dir"])
    m2 = pd.read_csv(run / "id_mapping_RESTRICTED.csv", dtype=str)
    assert not set(m1["account_id"]) & set(m2["account_id"])
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv")
    assert (pay["category"] == winback.ALL_CATEGORY).all()
    assert (pay["max_discount_rp"] == GOV["winback"]["max_discount_rp"]).all()
    assert "semua kategori" in (run / "management__summary.md").read_text(encoding="utf-8")
    assert e2.state["contact"]["locked_by"].get(r1["experiment_id"])


def test_simulation_baseline_for_store_wide_voucher(data):
    _, lines, _ = data
    ids = pd.Index(lines.loc[lines["account_id"].notna(), "account_id"].astype(str).unique()[:200])
    b = members.baseline(lines, ids, winback.ALL_CATEGORY, AS_OF, 14)
    assert (b["unit_price"] == b["ticket"]).all() and b["p0"].between(0, 1).all()
    r = members.real_purchase(lines, ids, winback.ALL_CATEGORY, AS_OF, AS_OF + pd.Timedelta(days=13),
                              AS_OF + pd.Timedelta(days=30))
    bought = r[r["real_buy"]]
    assert len(bought) and (bought["real_unit_price"] == bought["real_value"]).all()


def test_daily_runs_winback_step_in_simulation(data, tmp_path, monkeypatch):
    ds, lines, info = data
    monkeypatch.setattr(ops_commands, "load_source", lambda a: (ds, lines[lines["date"] < pd.Timestamp(a.as_of)], info))
    monkeypatch.setattr(ops_commands, "sources_for", lambda a: {})
    monkeypatch.setattr("hp.interfaces.cli.engine_commands.get_secret", lambda allow_demo=False: b"daily-wb")
    gov = tmp_path / "governance.json"
    gov.write_text(json.dumps(LOOSE), encoding="utf-8")
    state, wb_state = tmp_path / "simulation", tmp_path / "simulation_winback"
    a = SimpleNamespace(as_of=str(AS_OF.date()), sim_world=str(tmp_path / "sim_world"), state=str(state),
                        ops=str(tmp_path / "ops"), skip_sync=True,
                        skip_refresh=True, force=False, digest=False, config="config/pilot_config.json",
                        governance=str(gov), activation="config/activation.json", assume_app_consent=True,
                        source="pg", data=None, skip_backup=True, simulate="dasar", sim_config="config/simulation.json",
                        winback_config="config/winback_config.json", winback_state=str(wb_state), no_winback=False)
    ops_commands.cmd_daily(a)
    run = json.loads((tmp_path / "ops" / ops_commands.RUNS_FILE).read_text(encoding="utf-8").splitlines()[-1])
    steps = {s["step"]: s for s in run["steps"]}
    assert run["ok"] and steps["winback"]["detail"]["action"] == "LAUNCH"
    assert (wb_state / files.MARKER_FILE).exists() and (state / files.LEDGER_FILE).exists()
    assert set(ops_commands._engine_mirrors(a)) == {ops_commands.SIM_MIRROR, ops_commands.WORLD_MIRROR,
                                                    "simulation_winback"}
    assert (tmp_path / "sim_world" / "dasar" / "sim_world.json").exists()
    assert ops_commands._extra(SimpleNamespace()) == {}


def test_proof_includes_winback_section(data):
    ds, lines, _ = data
    sim = json.loads((ROOT / "config/simulation.json").read_text(encoding="utf-8"))
    sim["scenarios"] = {k: sim["scenarios"][k] for k in ("nol", "optimis")}
    sim["proof"].update({"seeds": 10})
    cal = {"pooled_slope": 3.0, "categories": {}, "as_of": str(AS_OF.date()), "pooled_cells": 0, "method": "uji"}
    dates = proof_service.starts(lines, 14, 28, 1)
    wb = proof_service.run(ds, lines, WB, LOOSE, b"proof", sim, cal, dates)
    start = wb["starts"][0]
    assert start["status"] == "GO" and start["category"] == winback.ALL_CATEGORY
    nol = wb["scenarios"]["nol"]["aggregate"]
    assert nol["n"] and nol["strategies"]["tanpa_promo"]["mean"] == 0 and nol["true_theta_mean"] <= 0
    res = {**proof_service.run(ds, lines, BASE, LOOSE, b"proof", sim, cal, dates), "winback": wb}
    md = proof_report.render(res)
    assert "## Mesin promosi kategori (PRM)" in md and "## Mesin win-back (WBK)" in md
    assert "kemiringan gabungan" in md and md.count("### Ketepatan keputusan mesin") == 2
