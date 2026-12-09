import json
from pathlib import Path

import numpy as np
import pandas as pd

from hp.application import simulation_service
from hp.application.sim_world import stock_days, suite
from hp.domain.simulation import response

ROOT = Path(__file__).resolve().parents[1]
SIM = json.loads((ROOT / "config/simulation.json").read_text(encoding="utf-8"))


def test_heterogeneity_boosts_rare_buyers_and_damps_near_certain_buyers():
    p0 = np.array([0.05, 0.5, 0.9])
    assert response.heterogeneity(p0, {}).tolist() == [1.0, 1.0, 1.0]
    assert response.heterogeneity(p0, {"heterogeneity": 1.0}).tolist() == [2.0, 0.5, 0.5]
    v = pd.DataFrame({"category": "C", "discount_pct": 10.0, "p0": [0.05, 0.9]})
    flat = simulation_service.lifts(v, {"pooled_slope": 2.0}, {**SIM["scenarios"]["dasar"]})
    het = simulation_service.lifts(v, {"pooled_slope": 2.0}, {**SIM["scenarios"]["dasar"], "heterogeneity": 1.0})
    assert flat[0] == flat[1] and het[0] > flat[0] > het[1]


def test_stock_follows_the_simulated_day():
    ds = {"store_sku": pd.DataFrame({"store_id": ["S1", "S1"], "sku": ["A", "B"]}),
          "stockout": pd.DataFrame({"store_id": ["S1"], "sku": ["C"]}), "stock_date": pd.Timestamp("2026-12-08"),
          stock_days.HISTORY: pd.DataFrame({"store_id": ["S1", "S1"], "sku": ["A", "C"],
                                            "date": pd.to_datetime(["2026-03-02", "2026-03-09"])})}
    pairs = stock_days.ranged(ds)
    d1 = stock_days.for_day(ds, "2026-03-02", pairs)
    assert d1["stock_date"] == pd.Timestamp("2026-03-02") and d1["stockout"]["sku"].tolist() == ["A"]
    assert sorted(d1["store_sku"]["sku"]) == ["B", "C"]
    gap = stock_days.for_day(ds, "2026-03-05", pairs)
    assert "stockout" not in gap and "stock_date" not in gap
    assert stock_days.for_day({k: v for k, v in ds.items() if k != stock_days.HISTORY}, "2026-03-02", None) is not None


def test_projected_days_carry_the_latest_real_stock_forward():
    hist = pd.DataFrame({"store_id": ["S1", "S1"], "sku": ["A", "C"], "date": pd.to_datetime(["2026-03-02", "2026-03-09"])})
    ds = {"store_sku": pd.DataFrame({"store_id": ["S1", "S1"], "sku": ["A", "B"]}),
          "stockout": pd.DataFrame({"store_id": ["S1"], "sku": ["B"]}), "stock_date": pd.Timestamp("2026-12-08"),
          stock_days.HISTORY: hist}
    pairs = stock_days.ranged(ds)
    future = stock_days.for_day(ds, "2027-01-05", pairs)
    assert future["stock_date"] == pd.Timestamp("2027-01-05")
    assert future["stock_source_date"] == pd.Timestamp("2026-12-08")
    assert future["stockout"]["sku"].tolist() == ["B"] and sorted(future["store_sku"]["sku"]) == ["A", "C"]
    loaded_only = {k: v for k, v in ds.items() if k not in ("stockout", "stock_date")}
    after_hist = stock_days.for_day(loaded_only, "2026-04-06", stock_days.ranged(loaded_only))
    assert after_hist["stock_source_date"] == pd.Timestamp("2026-03-09") and after_hist["stockout"]["sku"].tolist() == ["C"]
    empty = {**loaded_only, stock_days.HISTORY: hist.iloc[0:0]}
    assert "stockout" not in stock_days.for_day(empty, "2027-01-05", stock_days.ranged(empty))


def _summary(**kw):
    s = {"finished": True, "engines": [{"code": "PRM"}], "launches": 2, "scale_up": 0, "suspended": 0,
         "guard_events": 0, "wake": {"nbo_active": False, "nbo_reason": "x", "nbo_value": None, "avr_cycles": 3,
                                      "avr_launches": 0}}
    s.update(kw)
    return s


def test_checks_reflect_expectations():
    ok = {c["check"]: c["ok"] for c in suite.checks(_summary(), ["engines_ran", "some_launch", "no_scale_up",
                                                                 "some_scale_up", "nbo_awake", "nbo_not_positive",
                                                                 "avr_checked", "guardrail_hit"])}
    assert ok == {"engines_ran": True, "some_launch": True, "no_scale_up": True, "some_scale_up": False,
                  "nbo_awake": False, "nbo_not_positive": True, "avr_checked": True, "guardrail_hit": False}
    hit = suite.checks(_summary(suspended=1, finished=False), ["guardrail_hit", "engines_ran"])
    assert [c["ok"] for c in hit] == [True, False]


def test_engine_row_counts_launches_decisions_and_guardrails():
    st = {"history": [{"event": "LAUNCH"}, {"event": "DECISION", "decision": "SCALE_UP_CONTROLLED"},
                      {"event": "DECISION", "decision": "SUSPEND_GUARDRAIL"}, {"event": "CONTACT_CAP_BREACH"}],
          "registry": [{}, {}], "production": [{}], "status": "PRODUCTION"}
    r = suite.engine_row("availability", st)
    assert (r["code"], r["launches"], r["scale_up"], r["suspended"], r["guard_events"], r["experiments"]) == \
        ("AVR", 1, 1, 1, 1, 2)


def test_report_lists_every_scenario_and_failed_checks():
    s = suite.summarize("nol", "Efek nol", {"promotion": {"history": [{"event": "LAUNCH"}]}}, None, {}, True)
    s["checks"] = suite.checks(s, ["no_scale_up", "nbo_awake"])
    md = suite.report([s], {"start": "2026-01-05", "end": "2026-03-02", "every_days": 7})
    assert "| Efek nol | 1/2 |" in md and "Efek nol: NBO bangun" in md


def test_suite_config_covers_all_scenarios_with_expectations():
    spec = SIM["suite"]
    assert set(spec["scenarios"]) == set(SIM["scenarios"]) and set(spec["expect"]) <= set(spec["scenarios"])
    assert all(k in suite.LABELS for v in spec["expect"].values() for k in v)


def test_suite_uses_its_own_folders_and_projection_keeps_management_scenarios():
    import argparse
    from hp.interfaces.cli import sim_suite_commands as cmd
    a = argparse.Namespace(sim_config=str(ROOT / "config/simulation.json"), scenario=None, start=None, end=None,
                           every_days=None, state_root=None, out=None, data_cache=None, suite_out=None)
    cfg, names = cmd.settle(a)
    assert names == SIM["suite"]["scenarios"] and a.state_root == "outputs/sim_suite_state"
    assert a.out == "outputs/sim_suite_world" and a.suite_out == "outputs/sim_suite" and a.every_days == 7
    assert "sim_world_state" not in a.data_cache
    assert SIM["projection_scenarios"] == ["nol", "pesimis", "dasar", "optimis", "ekspansi", "ekspansi_antrean"]
