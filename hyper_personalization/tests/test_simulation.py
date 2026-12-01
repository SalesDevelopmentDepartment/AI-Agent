import copy
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from hp.application import proof_service, simulation_service
from hp.application.decision_engine import DecisionEngine
from hp.application.reports import proof_report
from hp.domain.sales.transactions import prepare_lines
from hp.domain.simulation import calibration, response
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.simulation import files
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.cli import ops_commands

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
SIM = json.loads((ROOT / "config/simulation.json").read_text(encoding="utf-8"))
GOV_SMALL = {**GOV, "min_plausible_effect_to_mde": 0.0}
CAL = {"pooled_slope": 3.0, "categories": {}, "as_of": "2026-04-06", "pooled_cells": 0, "method": "uji"}


@pytest.fixture(scope="module")
def world_data():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _vouchers(real_buy):
    n = len(real_buy)
    return pd.DataFrame({"voucher_id": [f"V{i}" for i in range(n)], "account_id": [f"A{i}" for i in range(n)],
                         "category": "coffee", "discount_pct": 10.0, "max_units": 2, "valid_from": "2026-05-01",
                         "valid_to": "2026-05-14", "valid_days": 14, "p0": 0.3, "ticket": 50000.0,
                         "unit_price": 25000.0, "margin": 0.2, "trip_net": 150000.0, "trip_margin": 0.15,
                         "real_buy": real_buy, "real_ts": pd.Timestamp("2026-05-03"), "real_store": "S01",
                         "real_value": 40000.0, "real_unit_price": 20000.0})


def test_without_lift_vouchers_only_subsidise_members_who_buy_anyway():
    v = _vouchers([True, False] * 500)
    o = response.respond(v, 1.0, SIM["scenarios"]["nol"], response.random_draws(len(v), np.random.default_rng(1)))
    assert not o["incremental"].any() and o.loc[~v["real_buy"], "contribution_delta"].eq(0).all()
    sub = o[o["subsidized"]]
    assert len(sub) > 0 and np.allclose(sub["contribution_delta"], -4000.0) and sub["viewed"].all()
    assert response.conversion(np.array([0.3]), 1.0)[0] == 0 and response.conversion(np.array([0.3]), 2.0)[0] > 0


def test_lift_creates_incremental_purchases_worth_basket_minus_discount_and_pull_forward():
    v = _vouchers([False] * 2000)
    sc = SIM["scenarios"]["dasar"]
    o = response.respond(v, 3.0, sc, response.random_draws(len(v), np.random.default_rng(2)))
    inc = o[o["incremental"]]
    expected = 50000 * 0.2 - 5000 + sc["new_trip_share"] * 100000 * 0.15 - sc["pull_forward_share"] * 50000 * 0.2
    assert 0.05 < o["incremental"].mean() < 0.5 and np.allclose(inc["contribution_delta"], expected)
    assert (inc["event_ts"] >= pd.Timestamp("2026-05-01")).all() and (inc["event_ts"] < pd.Timestamp("2026-05-15")).all()
    assert (response.hashed_uniform(["V1"], 1, "view") == response.hashed_uniform(["V1"], 1, "view")).all()


def test_calibration_recovers_positive_response_to_promo_depth():
    rng = np.random.default_rng(0)
    rows = []
    for s in range(4):
        for w in range(40):
            promo = rng.random() < 0.3
            day = pd.Timestamp("2025-06-02") + pd.Timedelta(weeks=w)
            for m in range(80):
                acc = f"S{s}M{m}"
                rows.append((f"T{s}{w}{m}o", day, f"S{s}", acc, "other", 1.0, 10000.0, 0.0, 8000.0))
                if rng.random() < (0.35 if promo else 0.2):
                    disc = 2000.0 if promo else 0.0
                    rows.append((f"T{s}{w}{m}c", day, f"S{s}", acc, "coffee", 1.0, 10000.0 - disc, disc, 7000.0))
    df = pd.DataFrame(rows, columns=["txn_id", "ts", "store_id", "account_id", "category", "qty", "net_sales",
                                     "discount_total", "cogs"])
    df["contribution"] = df["net_sales"] - df["cogs"]
    cal = calibration.promo_response(df, "2026-03-15", 365)
    assert cal["categories"]["coffee"]["raw_slope"] > 1.0 and calibration.slope_for(cal, "coffee") > 1.0
    assert calibration.slope_for(cal, "unknown") == cal["pooled_slope"]


def test_simulated_world_feeds_engine_with_synthetic_responses_and_funnel(world_data, tmp_path):
    ds, lines, info = world_data
    st = FileEngineStorage(tmp_path)
    home = ds["accounts"].set_index("account_id")["home_store_id"]
    world = simulation_service.SimulatedWorld(SIM["scenarios"]["optimis"], CAL, 7, lambda: files.run_payloads(tmp_path),
                                              st, home)
    eng = DecisionEngine(st, copy.deepcopy(BASE), GOV_SMALL, b"sim", **world.sources())
    day = pd.Timestamp("2026-04-06")
    assert eng.step(ds, world.augment(lines[lines["date"] < day], day), info, day)["action"] == "LAUNCH"
    later = pd.Timestamp("2026-05-04")
    seen = lines[lines["date"] < later]
    aug = world.augment(seen, later)
    sim = aug[aug["simulated"]]
    assert len(sim) > 0 and (sim["ts"] < later).all() and sim["txn_id"].str.startswith("SIM|").all()
    assert len(aug) == len(seen) + len(sim) and world.summary()["vouchers"] > 0
    again = world.augment(seen, later)
    assert again.loc[again["simulated"], "contribution"].sum() == pytest.approx(sim["contribution"].sum())
    exp = eng.state["active"]["experiment_id"]
    red = world.sources()["redemption"].redemptions(exp, day, later)
    assert len(red) == world.summary()["redeemed"] and red["discount"].gt(0).all()
    ev = world.sources()["exposure_events"].events(exp, day, later)
    assert set(ev["event_type"]) <= {"delivered", "viewed", "redeemed"} and (ev["event_type"] == "viewed").any()
    end = pd.Timestamp(eng.state["active"]["c1_end"])
    world.augment(lines[lines["date"] < end], end)
    assert list(tmp_path.glob(f"*/{simulation_service.VOUCHER_FILE}"))


def test_detection_check_has_few_false_alarms_and_catches_large_effects(world_data):
    ds, lines, info = world_data
    t0 = proof_service.starts(lines, 14, 28, 1)[0]
    p = proof_service.prepare_start(ds, lines, BASE, GOV_SMALL, b"proof", t0)
    assert p["status"] == "GO" and p["covers_stage2"]
    rows = {r["multiple"]: r for r in proof_service.operating(p, 60, 1, (0.0, 2.0))}
    assert rows[0.0]["scale"] <= 0.15 and rows[2.0]["scale"] >= 0.8


def test_proof_compares_strategies_and_renders_management_report(world_data):
    ds, lines, info = world_data
    cfg = copy.deepcopy(SIM)
    cfg["scenarios"] = {k: cfg["scenarios"][k] for k in ("nol", "optimis")}
    cfg["proof"].update({"seeds": 15})
    dates = proof_service.starts(lines, 14, 28, 1)
    res = proof_service.run(ds, lines, BASE, GOV_SMALL, b"proof", cfg, CAL, dates)
    nol = res["scenarios"]["nol"]["aggregate"]
    assert set(nol["strategies"]) == set(proof_service.STRATEGIES) and nol["strategies"]["tanpa_promo"]["mean"] == 0
    assert nol["true_theta_mean"] < 0 and nol["scale_when_harmful"] == 0
    assert nol["strategies"]["mesin"]["mean"] > nol["strategies"]["massal"]["mean"]
    md = proof_report.render(res)
    assert "SIMULASI" in md and "Uji deteksi" in md and proof_report.STRATEGY_LABELS["mesin"] in md


def test_daily_simulation_mode_uses_simulated_world_and_labels_alerts(world_data, tmp_path, monkeypatch):
    ds, lines, info = world_data
    monkeypatch.setattr(ops_commands, "load_source", lambda a: (ds, lines[lines["date"] < pd.Timestamp(a.as_of)], info))
    monkeypatch.setattr(ops_commands, "sources_for", lambda a: {})
    monkeypatch.setattr("hp.interfaces.cli.engine_commands.get_secret", lambda allow_demo=False: b"daily-sim")
    sim_cfg = tmp_path / "simulation.json"
    sim_cfg.write_text(json.dumps({**SIM, "default_slope": 3.0}), encoding="utf-8")
    state = tmp_path / "simulation"
    a = SimpleNamespace(as_of="2026-04-06", state=str(state), ops=str(tmp_path / "ops"), skip_sync=True,
                        skip_refresh=True, force=False, digest=True, config="config/pilot_config.json",
                        governance="config/governance.json", activation="config/activation.json",
                        assume_app_consent=True, source="pg", data=None, skip_backup=True,
                        simulate="dasar", sim_config=str(sim_cfg))
    ops_commands.cmd_daily(a)
    run = json.loads((tmp_path / "ops" / ops_commands.RUNS_FILE).read_text(encoding="utf-8").splitlines()[-1])
    assert run["ok"] and (state / files.MARKER_FILE).exists() and (state / files.CALIBRATION_FILE).exists()
    outbox = next((tmp_path / "ops" / "alerts").glob("*.jsonl")).read_text(encoding="utf-8")
    assert "[SIMULASI] Ringkasan harian" in outbox
    assert ops_commands._mirror(a) == ops_commands.SIM_MIRROR
    assert ops_commands._mirror(SimpleNamespace()) == ops_commands.ENGINE_MIRROR
