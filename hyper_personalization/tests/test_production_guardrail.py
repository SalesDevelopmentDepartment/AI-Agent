import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import holdout_service
from hp.application.dataset_service import offer_skus
from hp.application.decision_engine import DecisionEngine
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.sources.frames import FrameFeedbackSource, FrameInventorySource
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}
SECRET = b"production-guardrail-test"
PAYLOAD = "app_team__offer_payload_RESTRICTED.csv"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _big(df):
    df = df.copy()
    df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
    return df


def _production(world, tmp_path, **sources):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET, **sources)
    eng.step(ds, lines, info, "2026-04-06", _big)
    r = eng.step(ds, lines, info, eng.state["active"]["c1_end"], _big)
    assert r["decision"] == "SCALE_UP_CONTROLLED"
    p = eng.state["production"][0]
    assert p["current_rollout"] == p["since"] and len(p["rollout_runs"]) == 1
    return eng, p


def _population(eng, p):
    run = p["rollout_runs"][-1]
    log = eng.storage.read_frame(run, "global_holdout_log.csv")
    mp = eng.storage.read_frame(run, "id_mapping_RESTRICTED.csv", dtype={"account_id": "string"})
    return log.merge(mp, on="account_pid")


def _events(eng, name):
    return [h for h in eng.state["history"] if h["event"] == name]


def _home(ds):
    return ds["accounts"].set_index(ds["accounts"]["account_id"].astype(str))["home_store_id"].astype(str)


def test_production_stockout_blocks_store_from_next_rollout_but_keeps_holdout_itt(world, tmp_path):
    ds, lines, info = world
    inventory = FrameInventorySource(pd.DataFrame(columns=["store_id", "sku", "date", "on_hand"]))
    eng, p = _production(world, tmp_path, inventory=inventory)
    start = pd.Timestamp(p["current_rollout"])
    home = _home(ds)
    pop = _population(eng, p)
    store = pop.loc[~pop["holdout"], "account_id"].astype(str).map(home).value_counts().index[0]
    inv = pd.MultiIndex.from_product([sorted(home.unique()), offer_skus(ds, p["cfg"]),
                                      pd.date_range(start - pd.Timedelta(days=40), start + pd.Timedelta(days=60))],
                                     names=["store_id", "sku", "date"]).to_frame(index=False)
    inv["on_hand"] = np.where((inv["store_id"] == store) & (inv["date"] >= start), 0.0, 5.0)
    inventory.frame = inv
    eng.step(ds, lines, info, start + pd.Timedelta(days=3))
    p = eng.state["production"][0]
    assert p["blocked_stores"] == [store] and len(_events(eng, "PRODUCTION_STORE_BLOCK")) == 1
    assert list(tmp_path.glob("*production_guardrail_*/app_team__blocked_stores.csv"))
    eng.step(ds, lines, info, pd.Timestamp(p["next_rollout"]))
    assert len(p["rollout_runs"]) == 2
    pay = eng.storage.read_frame(p["rollout_runs"][-1], PAYLOAD, dtype={"account_id": "string"})
    assert len(pay) and not pay["account_id"].astype(str).map(home).eq(store).any()
    pop = _population(eng, p)
    assert pop.loc[~pop["holdout"], "account_id"].astype(str).map(home).eq(store).any()
    assert len(_events(eng, "PRODUCTION_STORE_BLOCK")) == 1


def test_production_opt_out_spike_vs_holdout_stops_policy(world, tmp_path):
    ds, lines, info = world
    feedback = FrameFeedbackSource(pd.DataFrame(columns=["account_id", "date", "kind"]))
    eng, p = _production(world, tmp_path, feedback=feedback)
    start = pd.Timestamp(p["current_rollout"])
    pop = _population(eng, p)
    recipients = pop.loc[~pop["holdout"], "account_id"].astype(str)
    feedback.frame = pd.DataFrame({"account_id": recipients.sample(frac=0.6, random_state=3).to_numpy(),
                                   "date": str((start + pd.Timedelta(days=1)).date()), "kind": "opt_out"})
    eng.step(ds, lines, info, start + pd.Timedelta(days=3))
    assert not any(x["experiment_id"] == p["experiment_id"] for x in eng.state["production"])
    stop = _events(eng, "PRODUCTION_STOP")
    assert len(stop) == 1 and stop[0]["reason"] == "guardrail"
    entry = next(e for e in eng.state["registry"] if e["experiment_id"] == p["experiment_id"])
    assert entry["status"] == "dihentikan (guardrail produksi)" and entry["stopped"]["reason"] == "guardrail"
    summary = list(tmp_path.glob("*production_stop_*/management__summary.md"))
    assert summary and "hentikan rollout produksi" in summary[0].read_text(encoding="utf-8")
    card = list(tmp_path.glob("*production_stop_*/data_science__model_card.md"))[0].read_text(encoding="utf-8")
    assert "Dihentikan dari produksi" in card


def test_balanced_production_feedback_keeps_policy(world, tmp_path):
    ds, lines, info = world
    feedback = FrameFeedbackSource(pd.DataFrame(columns=["account_id", "date", "kind"]))
    eng, p = _production(world, tmp_path, feedback=feedback)
    start = pd.Timestamp(p["current_rollout"])
    pop = _population(eng, p)
    feedback.frame = pd.DataFrame({"account_id": pop["account_id"].astype(str).sample(frac=0.05, random_state=4)
                                   .to_numpy(), "date": str((start + pd.Timedelta(days=1)).date()), "kind": "opt_out"})
    eng.step(ds, lines, info, start + pd.Timedelta(days=3))
    assert eng.state["production"][0]["guardrail"]["metrics"]["opt_out_rate_diff"] is not None
    assert not _events(eng, "PRODUCTION_STOP")


def test_production_without_sources_is_unmonitored_once(world, tmp_path):
    ds, lines, info = world
    eng, p = _production(world, tmp_path)
    start = pd.Timestamp(p["current_rollout"])
    eng.step(ds, lines, info, start + pd.Timedelta(days=1))
    eng.step(ds, lines, info, start + pd.Timedelta(days=2))
    logged = _events(eng, "PRODUCTION_GUARDRAIL_UNMONITORED")
    assert len(logged) == 1 and set(logged[0]["guardrails"]) == {"stockout", "opt_out", "complaint"}


def test_negative_holdout_marks_registry_as_stopped(world, tmp_path, monkeypatch):
    ds, lines, info = world
    eng, p = _production(world, tmp_path)
    real = holdout_service.evaluate

    def negative(*args, **kw):
        r = real(*args, **kw)
        r["verdict"] = "NEGATIVE"
        return r

    monkeypatch.setattr(holdout_service, "evaluate", negative)
    eng.step(ds, lines, info, pd.Timestamp(p["since"]) + pd.Timedelta(days=28))
    entry = next(e for e in eng.state["registry"] if e["experiment_id"] == p["experiment_id"])
    assert entry["status"] == "dihentikan (holdout negatif)"
    assert [h["reason"] for h in _events(eng, "PRODUCTION_STOP")] == ["holdout_negative"]
