import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import simulation_service
from hp.application.sim_world import journeys, measured, narrative, read_model
from hp.domain.simulation import ledger, pressure, synthetic_lines, truth
from hp.infrastructure.simulation import files
from hp.interfaces.web.sim_world_view import SimWorldApp

ROOT = Path(__file__).resolve().parents[1]
SIM = json.loads((ROOT / "config/simulation.json").read_text(encoding="utf-8"))
CAL = {"pooled_slope": 3.0, "categories": {}, "as_of": "2026-04-06", "pooled_cells": 0, "method": "uji"}


def _vouchers(n, program="promotion", start="2026-05-01", accounts=None, **extra):
    ids = accounts if accounts is not None else [f"ACC{i:05d}" for i in range(n)]
    v = pd.DataFrame({"voucher_id": [f"{program}-V{i}-{start}" for i in range(n)], "account_id": ids,
                      "experiment_id": f"EXP-{program}", "cohort": 1, "category": "coffee", "discount_pct": 10.0,
                      "max_units": 2, "valid_from": start, "valid_to": str((pd.Timestamp(start) + pd.Timedelta(days=13)).date()),
                      "valid_days": 14, "p0": 0.3, "ticket": 50000.0, "unit_price": 25000.0, "margin": 0.2,
                      "trip_net": 150000.0, "trip_margin": 0.15, "real_buy": [i % 2 == 0 for i in range(n)],
                      "real_ts": pd.Timestamp(start) + pd.Timedelta(days=2), "real_store": "S01", "real_value": 40000.0,
                      "real_unit_price": 20000.0, "channel": "push", "program": program})
    return v.assign(**extra)


def test_prior_contacts_count_offers_in_window_before_each_offer():
    v = pd.DataFrame({"account_id": ["A", "A", "A", "B", "A"],
                      "valid_from": ["2026-05-01", "2026-05-10", "2026-05-20", "2026-05-20", "2026-07-01"]})
    assert pressure.prior_contacts(v, 28).tolist() == [0, 1, 2, 0, 0]
    p = pressure.params({})
    assert pressure.view_factor(np.array([0, 3]), p)[1] < 1.0
    assert pressure.optout_probability(np.array([0, 5]), p)[1] > pressure.optout_probability(np.array([0]), p)[0]


def test_world_applies_fatigue_optouts_and_feedback_to_engine_sources():
    sc = {**SIM["scenarios"]["dasar"], "optout_base": 0.3, "optout_per_contact": 0.2}
    a = _vouchers(400)
    b = _vouchers(400, program="winback", start="2026-05-08", accounts=a["account_id"].tolist())
    v = pd.concat([a, b], ignore_index=True)
    o = simulation_service.simulate_world(v, CAL, sc, 7)
    assert (o.loc[400:, "contacts_window"] == 1).all() and (o.loc[:399, "contacts_window"] == 0).all()
    assert o["opted_out"].any() and (o.loc[o["opted_out"], "delivered"]).all()
    assert o.loc[o["viewed"], "view_ts"].notna().all() and o.loc[~o["viewed"], "view_ts"].isna().all()
    world = simulation_service.SimulatedWorld(sc, CAL, 7, lambda: [])
    world.outcomes = o
    ev = world.sources()["feedback"].events(pd.Timestamp("2026-04-01"), pd.Timestamp("2026-06-30"))
    assert set(ev["kind"]) <= {"opt_out", "complaint"} and (ev["kind"] == "opt_out").sum() == int(o["opted_out"].sum())
    gone = world.opted_out(pd.Timestamp("2026-06-30"))
    ds = {"accounts": pd.DataFrame({"account_id": a["account_id"], "marketing_consent": True})}
    after = world.apply_consent(ds, pd.Timestamp("2026-06-30"))["accounts"]
    assert set(after.loc[~after["marketing_consent"], "account_id"]) == gone and ds["accounts"]["marketing_consent"].all()


def test_truth_ledger_reconciles_costs_funding_and_net_value():
    v = _vouchers(600, program="supplier", funded_share=0.5)
    o = simulation_service.simulate_world(v, CAL, SIM["scenarios"]["optimis"], 3)
    t = truth.build(v, o, {"push": {"cost_rp": 100}})
    assert list(t.columns) == truth.COLUMNS and (t["code"] == "SUP").all()
    assert t["supplier_funding_rp"].sum() == pytest.approx(0.5 * o["discount_rp"].sum())
    assert t["channel_cost_rp"].sum() == pytest.approx(100 * o["delivered"].sum())
    assert t["true_net_rp"].sum() == pytest.approx(o["contribution_delta"].sum() + 0.5 * o["discount_rp"].sum()
                                                   - 100 * o["delivered"].sum())
    end = pd.Timestamp("2026-07-01")
    r = truth.realized(t, end)
    assert r["true_net_rp"].sum() == pytest.approx(t["true_net_rp"].sum())
    early = truth.realized(t, pd.Timestamp("2026-05-02"))
    assert early["redeemed"].sum() <= r["redeemed"].sum() and len(truth.realized(t, "2026-04-01")) == 0
    m = ledger.snapshot(t, end)
    assert m["programs"]["SUP"]["true_net_rp"] == pytest.approx(m["total"]["true_net_rp"])
    assert m["total"]["cost_rp"] == pytest.approx(m["total"]["discount_rp"] + m["total"]["points_cost_rp"]
                                                 + m["total"]["channel_cost_rp"] - m["total"]["supplier_funding_rp"])
    lines = synthetic_lines.build(v, o, None, end)
    assert lines["supplier_funding"].sum() == pytest.approx(t["supplier_funding_rp"].sum())


def test_points_cost_is_separated_from_discount():
    v = _vouchers(300, program="loyalty", benefit="points")
    o = simulation_service.simulate_world(v, CAL, SIM["scenarios"]["dasar"], 4)
    t = truth.build(v, o, {})
    assert t["discount_rp"].sum() == 0 and t["points_cost_rp"].sum() == pytest.approx(o["discount_rp"].sum())


def _state_root(tmp_path, program, v):
    root = tmp_path / ("mesin" if program == "promotion" else f"mesin_{program}")
    run = root / "2026-05-01_plan"
    run.mkdir(parents=True)
    pids = [f"p{i}" for i in range(len(v))]
    pd.DataFrame({"account_id": v["account_id"], "account_pid": pids}).to_csv(run / "id_mapping_RESTRICTED.csv", index=False)
    pd.DataFrame({"experiment_id": v["experiment_id"], "account_pid": pids, "s_flag": 1, "z_offer": 1, "cohort": 1,
                  "targeting_score": 0.7}).to_csv(run / "experiment_assignment.csv", index=False)
    hist = [{"date": "2026-04-30", "event": "LAUNCH", "experiment_id": "EXP-" + program, "category": "coffee",
             "discount_pct": 10, "n_accounts": len(v)},
            {"date": "2026-06-20", "event": "EVALUATE_STAGE1", "experiment_id": "EXP-" + program, "theta_H_net": 900.0,
             "ci": [-5000.0, 7000.0], "decision": "CONTINUE_TO_NEXT_STAGE"},
            {"date": "2026-06-20", "event": "DECISION", "experiment_id": "EXP-" + program, "decision": "STOP_NEGLIGIBLE"},
            {"date": "2026-06-21", "event": "PRODUCTION_ROLLOUT", "category": "coffee", "recipients": 12}]
    (root / "engine_state.json").write_text(json.dumps({"status": "IDLE", "history": hist}), encoding="utf-8")
    return root


def test_read_model_compares_truth_with_measurement_and_hides_identity(tmp_path):
    v = _vouchers(300)
    o = simulation_service.simulate_world(v, CAL, SIM["scenarios"]["dasar"], 5)
    t = truth.build(v, o, {})
    root = _state_root(tmp_path, "promotion", v)
    files.save_truth(root, t)
    back = files.load_truth(root)
    assert len(back) == len(t) and back["true_net_rp"].sum() == pytest.approx(t["true_net_rp"].sum())
    states = {"promotion": json.loads((root / "engine_state.json").read_text(encoding="utf-8"))}
    world, members = read_model.build({"promotion": str(root)}, back, states, "dasar", SIM["scenarios"]["dasar"],
                                      "2026-07-01", b"rahasia", every_days=14)
    assert world["label"] == "SIMULASI" and world["timeline"][-1]["date"] == "2026-07-01"
    ev = world["measured"]["evaluations"][0]
    expect = measured.true_theta(back, measured.assignments(root), "EXP-promotion", 1, pd.Timestamp("2026-06-20"))
    assert ev["true"] == pytest.approx(expect) and ev["covered"] == (-5000 <= expect <= 7000)
    assert world["measured"]["decisions"][0]["correct"] == (expect < 0)
    texts = [e["text"] for e in world["events"]]
    assert any("12 member baru" in x for x in texts) and not any("None" in x for x in texts)
    dump = json.dumps(members)
    assert members and not any(a in dump for a in v["account_id"]) and members[0]["member"].startswith("M-")
    assert journeys.pseudonym(b"rahasia", "A1") == journeys.pseudonym(b"rahasia", "A1") != journeys.pseudonym(b"x", "A1")
    out = read_model.write(tmp_path / "ui" / "dasar", world, members)
    app = SimWorldApp(str(tmp_path / "ui"))
    sc = app.handle("GET", "scenarios", {})
    assert sc["available"] and sc["scenarios"][0]["series"][-1]["net"] == world["timeline"][-1]["total"]["true_net_rp"]
    assert app.handle("GET", "world", {"scenario": ["dasar"]})["scenario"] == "dasar"
    assert app.handle("GET", "members", {})["label"] == "SIMULASI" and out.exists()
    with pytest.raises(FileNotFoundError):
        app.handle("GET", "rahasia", {})


def test_payloads_are_tagged_with_program_from_state_folder(tmp_path):
    assert files.program_of(tmp_path / "simulation") == "promotion"
    assert files.program_of(tmp_path / "simulation_winback") == "winback"
    assert files.program_of(tmp_path / "mesin_loyalty") == "loyalty"
    run = tmp_path / "simulation_bundle" / "2026-05-01_plan"
    run.mkdir(parents=True)
    _vouchers(3).drop(columns=["program"]).to_csv(run / files.PAYLOAD_FILE, index=False)
    assert (files.run_payloads(tmp_path / "simulation_bundle")[0][1]["program"] == "bundle").all()
    assert narrative.text({"event": "BIA_TUNED"}) is None


def test_engine_never_reads_the_truth_file():
    banned = ("TRUTH_FILE", "load_truth", truth.TRUTH_FILE)
    engine_dirs = [ROOT / "hp/application/engine", ROOT / "hp/domain/experiment", ROOT / "hp/domain/targeting",
                   ROOT / "hp/domain/planning", ROOT / "hp/domain/learning"]
    files_ = [ROOT / "hp/application/decision_engine.py"] + [p for d in engine_dirs for p in d.rglob("*.py")]
    hits = [str(p) for p in files_ if any(b in p.read_text(encoding="utf-8") for b in banned)]
    assert files_ and not hits


def _history():
    rows = []
    for d in pd.date_range("2025-06-02", "2026-11-30", freq="7D"):
        rows.append(("OLD", d, 10.0))
    for d in pd.date_range("2026-09-07", "2026-11-30", freq="14D"):
        rows.append(("NEW", d, 5.0))
    f = pd.DataFrame(rows, columns=["account_id", "date", "net_sales"])
    f["account_id"] = f["account_id"].astype("string")
    f["ts"] = f["date"] + pd.Timedelta(hours=10)
    f["txn_id"] = [f"T{i}" for i in range(len(f))]
    return f[["txn_id", "ts", "account_id", "net_sales", "date"]]


def test_projection_replays_last_year_for_established_and_recent_weeks_for_new_members():
    from hp.domain.simulation import projection
    lines = _history()
    full, info = projection.extend(lines, "2027-02-28", seed=3)
    p = full[full["date"] > lines["date"].max()]
    assert info["projected_lines"] == len(p) > 0 and info["established_members"] == 1
    assert p["txn_id"].str.startswith(projection.PREFIX).all() and p["txn_id"].is_unique
    assert (p["date"].dt.day_of_week == p["date"].iloc[0].day_of_week).all() and p["date"].max() <= pd.Timestamp("2027-02-28")
    old = p[p["account_id"] == "OLD"]
    src = lines[(lines["account_id"] == "OLD")].set_index("date")
    assert len(old) == len(pd.date_range("2026-12-07", "2027-02-28", freq="7D")) and all((d - pd.Timedelta(days=364)) in src.index for d in old["date"])
    new = p[p["account_id"] == "NEW"]
    assert len(new) > 0 and set(new["net_sales"]) == {5.0}
    again, _ = projection.extend(lines, "2027-02-28", seed=3)
    assert again["txn_id"].tolist() == full["txn_id"].tolist()
    with pytest.raises(ValueError):
        projection.project(lines, "2026-11-30", "2028-01-01")


def test_decision_correctness_follows_engine_definitions():
    plan = {"mei": 60000.0, "hurdle": 0.0}
    assert measured.correct("STOP_NEGLIGIBLE", 371.0, plan) and not measured.correct("STOP_NEGLIGIBLE", 90000.0, plan)
    assert measured.correct("SCALE_UP_CONTROLLED", 500.0, plan) and not measured.correct("SCALE_UP_CONTROLLED", -1.0, plan)
    assert measured.correct("STOP_NEGATIVE", -10.0, plan) and not measured.correct("STOP_NEGATIVE", 10.0, plan)
    assert measured.correct("STOP_NEGLIGIBLE", None, plan) is None
    assert measured.plans({"registry": [{"experiment_id": "E", "design": {"MDE_theta_H": 5.0}}]})["E"]["mei"] == 5.0
