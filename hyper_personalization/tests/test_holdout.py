import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import holdout_service
from hp.application.dataset_service import build_targeting
from hp.application.decision_engine import DecisionEngine
from hp.domain.experiment.holdout import global_holdout_mask
from hp.domain.experiment.randomization import pseudonymize
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}
SECRET = b"holdout-test"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _big_effect(df):
    df = df.copy()
    df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
    return df


def test_global_holdout_is_one_draw_per_member_for_every_policy():
    ids = [str(i) for i in range(20000)]
    a = global_holdout_mask(ids, SECRET, 0.1)
    assert 0.09 < a.mean() < 0.11
    assert (a == global_holdout_mask(ids, SECRET, 0.1)).all()
    assert not global_holdout_mask(ids, SECRET, None).any()


def test_holdout_members_are_excluded_from_experiments_with_reason(world):
    ds, lines, _ = world
    cfg = copy.deepcopy(BASE)
    cfg["offer"]["category"] = lines["category"].value_counts().index[0]
    cfg["eligibility"]["global_holdout_share"] = 0.1
    scored, _ = build_targeting(ds, lines, cfg, "2026-04-06", SECRET)
    held = global_holdout_mask(scored["account_id"], SECRET, 0.1)
    assert not scored.loc[held, "eligible"].any()
    assert (scored["ineligible_reason"] == "global_holdout").sum() > 0


def _lines(rows):
    df = pd.DataFrame(rows, columns=["account_id", "ts", "contribution", "category", "discount_total"])
    df["ts"] = pd.to_datetime(df["ts"])
    return df


def _population(treated, held):
    ids = treated + held
    return pd.DataFrame({"account_pid": pseudonymize(ids, SECRET), "holdout": [False] * len(treated) + [True] * len(held)})


def test_evaluate_detects_positive_effect_and_waiting_for_discount():
    rng = np.random.default_rng(0)
    treated = [f"t{i}" for i in range(300)]
    held = [f"h{i}" for i in range(100)]
    rows = []
    for a in treated + held:
        t = a.startswith("t")
        rows.append((a, "2026-01-10", 1000 + rng.normal(0, 50), "fruit", 0))
        rows.append((a, "2026-02-10", (1600 if t else 1000) + rng.normal(0, 50), "fruit", 500 if t else 0))
        rows.append((a, "2026-02-11", (100 if t else 400) + rng.normal(0, 20), "fruit", 0))
    r = holdout_service.evaluate(_lines(rows), _population(treated, held), "fruit", "2026-02-01", "2026-03-01", SECRET)
    assert r["verdict"] == "POSITIVE" and r["total"]["ci"][0] > 0
    assert r["waiting_for_discount"] is True
    assert r["n_production"] == 300 and r["n_holdout"] == 100


def test_evaluate_detects_negative_effect():
    treated = [f"t{i}" for i in range(200)]
    held = [f"h{i}" for i in range(100)]
    rows = [(a, "2026-02-10", 500.0 + (i % 7) if a.startswith("t") else 900.0 + (i % 7), "fruit", 0)
            for i, a in enumerate(treated + held)]
    r = holdout_service.evaluate(_lines(rows), _population(treated, held), "fruit", "2026-02-01", "2026-03-01", SECRET)
    assert r["verdict"] == "NEGATIVE" and r["total"]["ci"][1] < 0


def test_due_waits_for_minimum_days_and_interval():
    p = {"since": "2026-01-01"}
    assert not holdout_service.due(p, "2026-01-20")
    assert holdout_service.due(p, "2026-01-29")
    assert not holdout_service.due({**p, "holdout_last_eval": "2026-01-29"}, "2026-02-10")


def _scaled_up(world, tmp_path):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET)
    assert eng.step(ds, lines, info, "2026-04-06", _big_effect)["action"] == "LAUNCH"
    r = eng.step(ds, lines, info, eng.state["active"]["c1_end"], _big_effect)
    assert r["decision"] == "SCALE_UP_CONTROLLED" and eng.state["production"]
    return eng


def test_engine_evaluates_production_against_holdout_on_schedule(world, tmp_path):
    eng = _scaled_up(world, tmp_path)
    p = eng.state["production"][0]
    log = eng.storage.read_frame(p["rollout_runs"][0], "global_holdout_log.csv")
    assert log["holdout"].any() and (~log["holdout"]).any()
    eng.step(*world, pd.Timestamp(p["since"]) + pd.Timedelta(days=28))
    assert [h for h in eng.state["history"] if h["event"] == "HOLDOUT_EVAL"]
    assert p["holdout_results"] and list(tmp_path.glob("*holdout_*/holdout_evaluation.json"))
    n = len(p["holdout_results"])
    eng.step(*world, pd.Timestamp(p["since"]) + pd.Timedelta(days=35))
    assert len(p["holdout_results"]) == n


def test_negative_holdout_verdict_stops_production_policy(world, tmp_path, monkeypatch):
    eng = _scaled_up(world, tmp_path)
    p = eng.state["production"][0]
    real = holdout_service.evaluate

    def negative(*args, **kw):
        r = real(*args, **kw)
        r["verdict"] = "NEGATIVE"
        return r

    monkeypatch.setattr(holdout_service, "evaluate", negative)
    eng.step(*world, pd.Timestamp(p["since"]) + pd.Timedelta(days=28))
    assert not eng.state["production"]
    assert any(h["event"] == "PRODUCTION_STOP" for h in eng.state["history"])


def test_portfolio_dedupes_members_across_policies_and_scales_total():
    rng = np.random.default_rng(1)
    treated = [f"t{i}" for i in range(300)]
    held = [f"h{i}" for i in range(100)]
    rows = []
    for a in treated + held:
        t = a.startswith("t")
        rows.append((a, "2026-01-10", 1000 + rng.normal(0, 50), "fruit", 0))
        rows.append((a, "2026-02-10", (1300 if t else 1000) + rng.normal(0, 50), "fruit", 0))
    pop = _population(treated, held)
    policies = [{"category": "fruit", "experiment_id": "E1", "since": "2026-02-01", "status": "produksi", "population": pop},
                {"category": "veg", "experiment_id": "E2", "since": "2026-02-05", "status": "dihentikan (guardrail produksi)",
                 "ended": "2026-02-20", "reason": "guardrail", "population": pop.iloc[:200],
                 "holdout_results": [{"as_of": "2026-02-19", "verdict": "INCONCLUSIVE", "est": 10.0, "ci": [-5, 25]}]}]
    r = holdout_service.portfolio(_lines(rows), policies, "2026-03-01", SECRET)
    assert r["n_production"] == 300 and r["n_holdout"] == 100 and r["n_policies"] == 2 and r["since"] == "2026-02-01"
    assert r["verdict"] == "POSITIVE"
    assert r["incremental_total"]["est"] == pytest.approx(r["per_member"]["est"] * 300)
    assert r["incremental_total"]["ci"][0] == pytest.approx(r["per_member"]["ci"][0] * 300)
    md = "\n".join(holdout_service.portfolio_lines(r))
    assert "batas bawah" in md and "dihentikan (guardrail produksi)" in md and "belum dievaluasi" in md


def test_engine_writes_portfolio_after_holdout_evaluation(world, tmp_path):
    eng = _scaled_up(world, tmp_path)
    p = eng.state["production"][0]
    eng.step(*world, pd.Timestamp(p["since"]) + pd.Timedelta(days=28))
    f = eng.state["portfolio"]
    assert f["n_policies"] == 1 and f["policies"][0]["status"] == "produksi" and f["policies"][0]["last"]
    md = list(tmp_path.glob("*holdout_portfolio*/management__portfolio.md"))
    assert md and "Ekonomi pelanggan" in md[0].read_text(encoding="utf-8")
    assert [h for h in eng.state["history"] if h["event"] == "PORTFOLIO_EVAL"]
    e, s = f["economics"], eng.state["spend"]
    assert {"contribution", "discount_total", "net_sales"} <= set(e["measures"]) and "est" in e["active_rate"]
    assert s["experiment_vouchers"] > 0 and s["production_vouchers"] > 0 and s["production_max_rp"] > 0


def test_stopped_policy_stays_in_portfolio(world, tmp_path, monkeypatch):
    eng = _scaled_up(world, tmp_path)
    p = eng.state["production"][0]
    real = holdout_service.evaluate

    def negative(*args, **kw):
        r = real(*args, **kw)
        r["verdict"] = "NEGATIVE"
        return r

    monkeypatch.setattr(holdout_service, "evaluate", negative)
    eng.step(*world, pd.Timestamp(p["since"]) + pd.Timedelta(days=28))
    assert not eng.state["production"]
    ended = eng.state["production_ended"][0]
    assert ended["reason"] == "holdout_negative" and ended["holdout_results"]
    row = eng.state["portfolio"]["policies"][0]
    assert row["status"] == "dihentikan (holdout negatif)" and row["ended"]


def test_economics_separates_sales_discount_contribution_and_retention():
    from hp.application import economics_service
    rng = np.random.default_rng(3)
    treated, held = [f"t{i}" for i in range(400)], [f"h{i}" for i in range(400)]
    rows = []
    for a in treated + held:
        t = a.startswith("t")
        rows.append((a, "2026-01-10", 1000 + rng.normal(0, 50), "fruit", -20.0, 5000.0))
        if t or rng.random() < 0.7:
            rows.append((a, "2026-02-20", (1200 if t else 1000) + rng.normal(0, 50), "fruit", -(120.0 if t else 20.0),
                         6000.0 if t else 5000.0))
    lines = pd.DataFrame(rows, columns=["account_id", "ts", "contribution", "category", "discount_total", "net_sales"])
    lines["ts"] = pd.to_datetime(lines["ts"])
    pop = holdout_service.merged_population([{"population": _population(treated, held)}])
    spend = {"experiment_vouchers": 10, "experiment_max_rp": 1000.0, "production_vouchers": 40, "production_max_rp": 4000.0}
    r = economics_service.economics(lines, pop, "2026-02-01", "2026-03-01", SECRET, spend)
    m = r["measures"]
    assert m["discount_total"]["est"] > 50 and m["discount_total"]["ci"][0] > 0
    assert m["contribution"]["est"] > 0 and m["net_sales"]["est"] > 0
    assert r["active_rate"]["production"] == 1.0 and r["active_rate"]["ci"][0] > 0
    assert r["contribution_per_discount"] == pytest.approx(m["contribution"]["est"] / m["discount_total"]["est"])
    text = "\n".join(economics_service.summary_lines(r))
    assert "Retensi" in text and "Rp5.000" in text and "Setiap Rp1 diskon" in text
