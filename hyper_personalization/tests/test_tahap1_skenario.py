import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application.dataset_service import offer_skus
from hp.application.decision_engine import DecisionEngine
from hp.domain.engine.freshness import assess, data_through
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.sources.frames import FrameDeliverySource, FrameFeedbackSource, FrameInventorySource
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
BASE["offer"]["unit"] = "category"
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}
SECRET = b"tahap1-skenario"
T0 = "2026-04-06"
PAYLOAD = "app_team__offer_payload_RESTRICTED.csv"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _effect(rp):
    def f(df):
        df = df.copy()
        df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, rp, 0.0)
        return df
    return f


def _until(lines, day):
    return lines[lines["date"] < pd.Timestamp(day)]


def _engine(tmp_path, **sources):
    return DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET, **sources)


def _events(eng, name):
    return [h for h in eng.state["history"] if h["event"] == name]


def test_partial_last_day_is_not_counted_as_complete():
    days = pd.date_range("2026-03-01", "2026-03-31")
    rows = pd.DataFrame({"date": np.repeat(days, 100)})
    partial = pd.concat([rows, pd.DataFrame({"date": [pd.Timestamp("2026-04-01")] * 10})])
    assert data_through(partial, "2026-04-02", 0.5) == pd.Timestamp("2026-03-31")
    assert data_through(rows, "2026-04-02", 0.5) == pd.Timestamp("2026-03-31")
    f = assess(rows, "2026-04-05", {"max_lag_days": 2})
    assert f["lag_days"] == 4 and f["stale"]
    assert not assess(rows, "2026-04-03", {"max_lag_days": 2})["stale"]
    assert assess(rows.iloc[:0], "2026-04-03", {})["stale"]


def test_late_data_holds_launch_then_resumes_automatically(world, tmp_path):
    ds, lines, info = world
    eng = _engine(tmp_path)
    late = _until(lines, "2026-04-01")
    r = eng.step(ds, late, info, T0)
    assert r["action"] == "HOLD_STALE_DATA" and r["lag_days"] == 5 and r["through"] == "2026-03-31"
    assert eng.step(ds, late, info, "2026-04-07")["action"] == "HOLD_STALE_DATA"
    assert len(_events(eng, "DATA_STALE")) == 1 and eng.state["status"] == "IDLE" and eng.state["active"] is None
    pack = list(tmp_path.glob("*data_stale*/management__summary.md"))
    assert len(pack) == 1 and "DBA" in pack[0].read_text(encoding="utf-8")
    assert eng.step(ds, lines, info, "2026-04-08")["action"] == "LAUNCH"
    assert len(_events(eng, "DATA_RECOVERED")) == 1


def test_late_data_postpones_evaluation_until_outcome_window_is_complete(world, tmp_path):
    ds, lines, info = world
    eng = _engine(tmp_path)
    eng.step(ds, lines, info, T0, _effect(300000.0))
    due = pd.Timestamp(eng.state["active"]["c1_end"])
    r = eng.step(ds, _until(lines, due - pd.Timedelta(days=1)), info, due, _effect(300000.0))
    assert r["action"] == "WAIT_DATA" and eng.state["status"] == "RUNNING_STAGE1"
    assert not _events(eng, "EVALUATE_STAGE1")
    r = eng.step(ds, lines, info, due + pd.Timedelta(days=1), _effect(300000.0))
    assert r["action"] == "DECISION" and r["decision"] == "SCALE_UP_CONTROLLED"


def test_late_data_skips_production_rollout_until_data_returns(world, tmp_path):
    ds, lines, info = world
    eng = _engine(tmp_path)
    eng.step(ds, lines, info, T0, _effect(300000.0))
    eng.step(ds, lines, info, eng.state["active"]["c1_end"], _effect(300000.0))
    p = eng.state["production"][0]
    nxt = pd.Timestamp(p["next_rollout"])
    n = len(p["rollout_runs"])
    eng.step(ds, _until(lines, nxt - pd.Timedelta(days=5)), info, nxt)
    assert len(p["rollout_runs"]) == n
    eng.step(ds, lines, info, nxt + pd.Timedelta(days=1))
    assert len(p["rollout_runs"]) == n + 1


def test_negative_effect_stops_experiment_and_excludes_category(world, tmp_path):
    ds, lines, info = world
    eng = _engine(tmp_path)
    eng.step(ds, lines, info, T0, _effect(-300000.0))
    a = eng.state["active"]
    r = eng.step(ds, lines, info, a["c1_end"], _effect(-300000.0))
    assert r["action"] == "DECISION" and r["decision"] == "STOP_NEGATIVE"
    assert eng.state["excluded"][a["category"]] == "ALL" and not eng.state["production"]
    reg = [e for e in eng.state["registry"] if e["experiment_id"] == a["experiment_id"]]
    assert reg and reg[0]["status"] != "produksi"


def test_stockout_delivery_failure_and_opt_out_at_once_are_all_handled(world, tmp_path):
    ds, lines, info = world
    stores = sorted(ds["accounts"]["home_store_id"].astype(str).unique())
    inventory = FrameInventorySource(pd.DataFrame(columns=["store_id", "sku", "date", "on_hand"]))
    delivery = FrameDeliverySource(None)
    feedback = FrameFeedbackSource(pd.DataFrame(columns=["account_id", "date", "kind"]))
    eng = _engine(tmp_path, inventory=inventory, delivery=delivery, feedback=feedback)
    assert eng.step(ds, lines, info, T0)["action"] == "LAUNCH"
    a = eng.state["active"]
    skus = offer_skus(ds, a["cfg"])
    inv = pd.MultiIndex.from_product([stores, skus, pd.date_range("2026-03-01", "2026-04-30")],
                                     names=["store_id", "sku", "date"]).to_frame(index=False)
    inv["on_hand"] = np.where((inv["store_id"] == stores[0]) & (inv["date"] >= pd.Timestamp(T0)), 0.0, 5.0)
    inventory.frame = inv
    pay = eng.storage.read_frame(a["plan_dir"], PAYLOAD)
    delivery.frame = pd.DataFrame({"voucher_id": pay["voucher_id"], "delivered": np.arange(len(pay)) % 2 == 0,
                                   "attempts": 1})
    r = eng.step(ds, lines, info, "2026-04-09")
    assert r["action"] == "WAIT" and eng.state["active"]["blocked_stores"] == [stores[0]]
    assert len(_events(eng, "DELIVERY_ALERT")) == 1
    asg, mp = eng.ctx.assignment()
    treated = asg.merge(mp, on="account_pid").query("z_offer == 1")["account_id"].astype(str)
    feedback.frame = pd.DataFrame({"account_id": treated.sample(frac=0.2, random_state=1).to_numpy(),
                                   "date": "2026-04-09", "kind": "opt_out"})
    r = eng.step(ds, lines, info, "2026-04-10")
    assert r["action"] == "DECISION" and r["decision"] == "SUSPEND_GUARDRAIL"
    assert eng.state["status"] == "IDLE" and eng.state["excluded"][a["category"]] == "ALL"
    assert len(_events(eng, "GUARDRAIL_STORE_BLOCK")) == 1
