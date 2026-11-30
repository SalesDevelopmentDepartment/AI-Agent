import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application.dataset_service import offer_skus
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import launch
from hp.application.guardrail_service import monitor, summary_lines
from hp.domain.guardrails.rules import rate_diff, store_stockout_change
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.sources.frames import FrameFeedbackSource, FrameInventorySource
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}
SECRET = b"guardrail-test"
T0 = "2026-04-06"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _inventory(stores, skus, start, end, empty_store=None, from_day=None):
    days = pd.date_range(start, end, freq="D", inclusive="left")
    idx = pd.MultiIndex.from_product([stores, skus, days], names=["store_id", "sku", "date"]).to_frame(index=False)
    idx["on_hand"] = 5.0
    if empty_store is not None:
        idx.loc[(idx["store_id"] == empty_store) & (idx["date"] >= pd.Timestamp(from_day)), "on_hand"] = 0.0
    return idx


def _launched(world, tmp_path, **sources):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET, **sources)
    assert eng.step(ds, lines, info, T0)["action"] == "LAUNCH"
    return eng


def _accounts(eng):
    asg, mp = eng.ctx.assignment()
    return asg.merge(mp, on="account_pid")


def test_store_stockout_change_counts_only_ranged_pairs_and_compares_to_baseline():
    inv = pd.concat([
        _inventory(["A", "B"], ["s1"], "2026-01-01", "2026-01-15", empty_store="A", from_day="2026-01-08"),
        pd.DataFrame({"store_id": "A", "sku": "never", "date": pd.date_range("2026-01-01", periods=14), "on_hand": 0.0}),
    ])
    out = store_stockout_change(inv, ["s1", "never"], "2026-01-01", "2026-01-08", "2026-01-15").set_index("store_id")
    assert out.loc["A", "baseline_share"] == 0 and out.loc["A", "increase"] == pytest.approx(1.0)
    assert out.loc["B", "increase"] == 0 and out.loc["A", "sku_days"] == 7


def test_rate_diff_compares_treated_and_control():
    asg = pd.DataFrame({"account_id": ["1", "2", "3", "4"], "z_offer": [1, 1, 0, 0]})
    ev = pd.DataFrame({"account_id": ["1", "2", "3"], "date": ["2026-01-02"] * 3, "kind": ["opt_out", "opt_out", "complaint"]})
    r = rate_diff(asg, ev, "opt_out", "2026-01-01", "2026-01-10")
    assert r["treated_rate"] == 1.0 and r["control_rate"] == 0.0 and r["diff"] == 1.0


def test_monitor_reports_unmonitored_instead_of_passing_silently():
    r = monitor(assignment=pd.DataFrame({"account_id": ["1"], "z_offer": [1]}), test_skus=["s"], start="2026-01-01",
                as_of="2026-01-05", thresholds=GOV["guardrails"], inventory=None, feedback=None)
    assert set(r["unmonitored"]) == {"stockout", "opt_out", "complaint"} and not r["suspend"]


def test_stockout_spike_blocks_store_from_new_offers_but_keeps_itt(world, tmp_path):
    ds = world[0]
    stores = sorted(ds["accounts"]["home_store_id"].astype(str).unique())
    holder = {}
    inventory = FrameInventorySource(pd.DataFrame(columns=["store_id", "sku", "date", "on_hand"]))
    eng = _launched(world, tmp_path, inventory=inventory)
    skus = offer_skus(ds, eng.state["active"]["cfg"])
    inventory.frame = _inventory(stores, skus, "2026-03-01", "2026-05-01", empty_store=stores[0], from_day=T0)
    holder["n_before"] = len(_accounts(eng))
    r = eng.step(*world, "2026-04-13")
    a = eng.state["active"]
    assert r["action"] == "WAIT" and a["blocked_stores"] == [stores[0]]
    assert any(h["event"] == "GUARDRAIL_STORE_BLOCK" for h in eng.state["history"])
    block_dirs = list(tmp_path.glob("*guardrail*"))
    assert block_dirs and (block_dirs[0] / "app_team__blocked_stores.csv").exists()
    run = eng.storage.new_run(pd.Timestamp("2026-04-20"), "cohort2_check")
    launch.launch_cohort(eng.ctx, ds, world[1], 2, pd.Timestamp("2026-04-20"), pd.Timestamp("2026-05-20"), run)
    pay = pd.read_csv(Path(run) / "app_team__offer_payload_RESTRICTED.csv", dtype={"account_id": str})
    home = ds["accounts"].set_index(ds["accounts"]["account_id"].astype(str))["home_store_id"].astype(str)
    assert len(pay) and not pay["account_id"].map(home).eq(stores[0]).any()
    assert len(_accounts(eng)) == holder["n_before"]


def test_opt_out_spike_in_treatment_suspends_experiment(world, tmp_path):
    feedback = FrameFeedbackSource(pd.DataFrame(columns=["account_id", "date", "kind"]))
    eng = _launched(world, tmp_path, feedback=feedback)
    acc = _accounts(eng)
    treated = acc.loc[acc["z_offer"] == 1, "account_id"].astype(str)
    feedback.frame = pd.DataFrame({"account_id": treated.sample(frac=0.2, random_state=1).to_numpy(),
                                   "date": "2026-04-09", "kind": "opt_out"})
    category = eng.state["active"]["category"]
    r = eng.step(*world, "2026-04-13")
    assert r["action"] == "DECISION" and r["decision"] == "SUSPEND_GUARDRAIL"
    assert eng.state["status"] == "IDLE" and eng.state["excluded"][category] == "ALL"
    summary = (Path(r["dir"]) / "management__summary.md").read_text(encoding="utf-8")
    assert "max_opt_out_rate_diff" in summary and "hentikan semua offer" in summary


def test_balanced_feedback_does_not_suspend(world, tmp_path):
    feedback = FrameFeedbackSource(pd.DataFrame(columns=["account_id", "date", "kind"]))
    eng = _launched(world, tmp_path, feedback=feedback)
    acc = _accounts(eng)
    feedback.frame = pd.DataFrame({"account_id": acc["account_id"].astype(str).sample(frac=0.05, random_state=2).to_numpy(),
                                   "date": "2026-04-09", "kind": "opt_out"})
    assert eng.step(*world, "2026-04-13")["action"] == "WAIT"


def test_missing_sources_are_logged_once_and_cycle_continues(world, tmp_path):
    eng = _launched(world, tmp_path)
    assert eng.step(*world, "2026-04-13")["action"] == "WAIT"
    assert eng.step(*world, "2026-04-14")["action"] == "WAIT"
    logged = [h for h in eng.state["history"] if h["event"] == "GUARDRAIL_UNMONITORED"]
    assert len(logged) == 1 and set(logged[0]["guardrails"]) == {"stockout", "opt_out", "complaint"}


def test_rate_diff_is_not_significant_when_control_group_is_tiny():
    asg = pd.DataFrame({"account_id": [str(i) for i in range(97)], "z_offer": [1] * 93 + [0] * 4})
    ev = pd.DataFrame({"account_id": [str(i) for i in range(5)], "date": "2026-01-02", "kind": "opt_out"})
    r = rate_diff(asg, ev, "opt_out", "2026-01-01", "2026-01-10")
    assert r["control_rate"] == 0 and r["diff"] > 0.05 and r["lower"] < 0


def _noisy_inventory(stores, skus, start, days, base_rate, spike_store=None, spike_from=None, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.MultiIndex.from_product([stores, skus, pd.date_range(start, periods=days)],
                                     names=["store_id", "sku", "date"]).to_frame(index=False)
    day_shock = {d: rng.random() < base_rate for d in idx["date"].unique()}
    oos = idx["date"].map(day_shock).to_numpy() & (rng.random(len(idx)) < 0.8)
    if spike_store is not None:
        oos = oos | ((idx["store_id"] == spike_store) & (idx["date"] >= pd.Timestamp(spike_from))).to_numpy()
    idx["on_hand"] = np.where(oos, 0.0, 5.0)
    idx.loc[idx["date"] == idx["date"].min(), "on_hand"] = 5.0
    return idx


def test_natural_stockout_fluctuation_does_not_block_stores():
    stores, skus = [f"T{i:02d}" for i in range(40)], [f"s{i}" for i in range(8)]
    inv = _noisy_inventory(stores, skus, "2026-01-01", 42, 0.3, seed=4)
    r = monitor(assignment=pd.DataFrame({"account_id": ["1"], "z_offer": [1]}), test_skus=skus, start="2026-01-29",
                as_of="2026-02-12", thresholds=GOV["guardrails"], inventory=FrameInventorySource(inv), feedback=None)
    assert r["metrics"]["stores_stockout_above_limit"] > 0 and not r["blocked_stores"]


def test_sustained_stockout_spike_is_still_blocked_and_released_after_recovery():
    stores, skus = [f"T{i:02d}" for i in range(10)], [f"s{i}" for i in range(8)]
    inv = _noisy_inventory(stores, skus, "2026-01-01", 42, 0.1, spike_store="T03", spike_from="2026-01-29", seed=2)
    args = dict(assignment=pd.DataFrame({"account_id": ["1"], "z_offer": [1]}), test_skus=skus,
                thresholds=GOV["guardrails"], inventory=FrameInventorySource(inv), feedback=None)
    assert monitor(start="2026-01-29", as_of="2026-02-12", **args)["blocked_stores"] == ["T03"]
    inv.loc[(inv["store_id"] == "T03") & (inv["date"] >= "2026-02-12"), "on_hand"] = 5.0
    inv2 = pd.concat([inv, _noisy_inventory(stores, skus, "2026-02-12", 14, 0.1, seed=3)]).drop_duplicates(
        ["store_id", "sku", "date"])
    args["inventory"] = FrameInventorySource(inv2)
    assert "T03" not in monitor(start="2026-02-12", as_of="2026-02-26", **args)["blocked_stores"]


def test_store_wide_shift_is_reported_as_systemic_not_mass_blocked():
    stores, skus = [f"T{i:02d}" for i in range(20)], [f"s{i}" for i in range(8)]
    inv = _noisy_inventory(stores, skus, "2026-01-01", 42, 0.05, seed=5)
    late = inv["date"] >= pd.Timestamp("2026-01-29")
    shock = np.random.default_rng(9).random(late.sum()) < 0.3
    inv.loc[late[late].index[shock], "on_hand"] = 0.0
    r = monitor(assignment=pd.DataFrame({"account_id": ["1"], "z_offer": [1]}), test_skus=skus, start="2026-01-29",
                as_of="2026-02-12", thresholds=GOV["guardrails"], inventory=FrameInventorySource(inv), feedback=None)
    assert r["systemic_stockout"]["flag"] and len(r["blocked_stores"]) <= 2
    assert any("sistemik" in x for x in summary_lines(r))
