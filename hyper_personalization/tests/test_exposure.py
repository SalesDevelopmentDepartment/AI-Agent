import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import exposure_service
from hp.application.decision_engine import DecisionEngine
from hp.application.engine.exposure_check import PAYLOAD_FILE
from hp.domain.exposure.funnel import failure_flag, funnel
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.sources.frames import FrameDeliverySource, FrameExposureEventSource, FrameRedemptionSource
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
BASE["offer"]["unit"] = "category"
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}
SECRET = b"exposure-test"
T0 = "2026-04-06"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _recipients(n=100):
    return pd.DataFrame({"account_id": [str(i) for i in range(n)], "voucher_id": [f"V{i}" for i in range(n)],
                         "cohort": [1 + i % 2 for i in range(n)]})


def test_funnel_counts_each_step_and_marks_unmonitored_steps():
    t = funnel(_recipients(), {f"V{i}" for i in range(80)}, None, {str(i) for i in range(10)}).set_index("group")
    assert t.loc["total", "assigned"] == 100 and t.loc["total", "delivered_rate"] == pytest.approx(0.8)
    assert t.loc["total", "viewed"] is None and t.loc["total", "redeemed"] == 10
    assert {"cohort 1", "cohort 2"} <= set(t.index)


def test_failure_flag_needs_rate_above_limit_with_evidence():
    assert failure_flag(50, 100, 0.2, 30)["flagged"]
    assert not failure_flag(10, 40, 0.2, 30)["flagged"]
    assert not failure_flag(9, 10, 0.2, 30)["flagged"]


def test_measure_detects_contamination_from_control_redemptions():
    red = FrameRedemptionSource(pd.DataFrame({"account_id": ["5", "c1", "c2"], "date": ["2026-01-05"] * 3,
                                              "units": 1, "discount": 1000}))
    r = exposure_service.measure(recipients=_recipients(), control_ids=["c1", "c2", "c3"], experiment_id="E",
                                 start="2026-01-01", as_of="2026-01-10", thresholds={}, redemption=red,
                                 delivery=None, events=None)
    assert r["contamination"] == ["c1", "c2"] and any("Kontaminasi" in a for a in r["alerts"])
    assert set(r["unmonitored"]) == {"delivered", "viewed"}


def _payload(eng):
    return eng.storage.read_frame(eng.state["active"]["plan_dir"], PAYLOAD_FILE, dtype={"account_id": "string"})


def test_delivery_failure_alerts_once_and_lists_failed_vouchers(world, tmp_path):
    ds, lines, info = world
    delivery = FrameDeliverySource(None)
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET, delivery=delivery)
    assert eng.step(ds, lines, info, T0)["action"] == "LAUNCH"
    pay = _payload(eng)
    delivery.frame = pd.DataFrame({"voucher_id": pay["voucher_id"], "delivered": np.arange(len(pay)) % 2 == 0,
                                   "attempts": 1})
    eng.step(ds, lines, info, "2026-04-09")
    eng.step(ds, lines, info, "2026-04-10")
    alerts = [h for h in eng.state["history"] if h["event"] == "DELIVERY_ALERT"]
    expected = float((~delivery.frame["delivered"]).mean())
    assert len(alerts) == 1 and alerts[0]["failure_rate"] == pytest.approx(expected)
    files = list(tmp_path.glob("*exposure*/app_team__delivery_failures_RESTRICTED.csv"))
    assert len(files) == 1
    failed = pd.read_csv(files[0])
    assert len(failed) == (~delivery.frame["delivered"]).sum()
    assert eng.state["active"]["exposure"]["funnel"]["delivered_rate"] == pytest.approx(1 - expected)


def test_control_redemption_is_flagged_as_contamination(world, tmp_path):
    ds, lines, info = world
    red = FrameRedemptionSource(None)
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET, redemption=red)
    eng.step(ds, lines, info, T0)
    asg, mp = eng.ctx.assignment()
    control = asg.merge(mp, on="account_pid").query("z_offer == 0")["account_id"].astype(str).head(3)
    red.frame = pd.DataFrame({"account_id": control.to_numpy(), "date": "2026-04-08", "units": 1, "discount": 500})
    eng.step(ds, lines, info, "2026-04-09")
    assert any(h["event"] == "CONTAMINATION" and h["accounts"] == 3 for h in eng.state["history"])


def test_without_sources_exposure_is_unmonitored_once(world, tmp_path):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET)
    eng.step(ds, lines, info, T0)
    eng.step(ds, lines, info, "2026-04-09")
    eng.step(ds, lines, info, "2026-04-10")
    logged = [h for h in eng.state["history"] if h["event"] == "EXPOSURE_UNMONITORED"]
    assert len(logged) == 1 and set(logged[0]["steps"]) == {"delivered", "viewed", "redeemed"}
    assert eng.state["active"]["exposure"]["funnel"]["delivered_rate"] is None


def test_evaluation_report_includes_funnel(world, tmp_path):
    ds, lines, info = world

    def big(df):
        df = df.copy()
        df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
        return df

    events = FrameExposureEventSource(None)
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET, exposure_events=events)
    eng.step(ds, lines, info, T0, big)
    pay = _payload(eng)
    events.frame = pd.DataFrame({"account_pid": "x", "voucher_id": pay["voucher_id"].head(40), "event_type": "viewed",
                                 "event_ts": pd.Timestamp("2026-04-08")})
    r = eng.step(ds, lines, info, eng.state["active"]["c1_end"], big)
    text = "".join(p.read_text(encoding="utf-8") for p in Path(r["dir"]).glob("*.md"))
    assert "Exposure dan funnel" in text and "dilihat" in text
