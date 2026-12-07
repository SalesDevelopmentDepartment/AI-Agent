import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application.decision_engine import DecisionEngine
from hp.application.sim_world import narrative
from hp.domain.sales.transactions import prepare_lines
from hp.domain.winback import segments
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
WB = json.loads((ROOT / "config/winback_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0,
       "wbk_ml": {"enabled": False}}
SECRET = b"ladder-test"
T0 = "2026-06-01"


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=4000, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_segments_split_value_and_lapse_depth_and_cap_allowance():
    assert list(segments.depth([1.6, 3.5, 7.0])) == ["awal", "jauh", "sangat_jauh"]
    t = segments.tier(pd.Series([10.0, 20.0, 30.0, 40.0, 50.0, 60.0]))
    assert t[0] == "rendah" and t[-1] == "tinggi"
    a = segments.allowance(pd.Series([2_000_000.0, 100_000.0, -5.0]), 0.1, 50_000)
    assert list(a) == [50_000.0, 5_000.0, 0.0]
    c = pd.DataFrame({"allowance_rp": [40_000.0, 30_000.0, 4_000.0], "score": [0.2, 0.9, 1.0]})
    assert list(segments.ladder_pick(c, 5_000, None)["allowance_rp"]) == [30_000.0, 40_000.0]
    assert list(segments.ladder_pick(c, 5_000, 35_000)["allowance_rp"]) == [30_000.0]


def _big(df):
    df = df.copy()
    df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
    return df


def test_message_first_then_value_based_voucher_for_members_still_away(data, tmp_path):
    ds, lines, info = data
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(WB), GOV, SECRET)
    assert eng.step(ds, lines, info, T0, _big)["action"] == "LAUNCH"
    a = eng.state["active"]
    pay = pd.read_csv(Path(a["plan_dir"]) / "app_team__offer_payload_RESTRICTED.csv")
    assert (pay["discount_pct"] == 0).all() and (pay["arm"] == "message_only").all()
    _, mp = eng.ctx.assignment()
    assert {"segment", "allowance_rp"} <= set(mp.columns)
    assert mp["allowance_rp"].max() <= GOV["winback"]["max_discount_rp"]
    step = a["ladder"][0]
    eng.step(ds, lines, info, step["due"], _big)
    step = eng.state["active"]["ladder"][0]
    assert step["sent"]
    v = pd.read_csv(Path(step["run"]) / "app_team__offer_payload_RESTRICTED.csv", dtype={"account_id": str})
    assert len(v) == step["vouchers"] and (v["max_discount_rp"] >= GOV["winback"]["min_voucher_rp"]).all()
    came = set(lines.loc[(lines["ts"] >= pd.Timestamp(T0)) & (lines["ts"] < pd.Timestamp(step["due"])), "account_id"].astype(str))
    assert not set(v["account_id"]) & came
    ev = [h for h in eng.state["history"] if h["event"] == "LADDER_VOUCHER"]
    assert len(ev) == 1 and narrative.text(ev[0])[0].startswith("Voucher langkah 2")
    r = eng.step(ds, lines, info, eng.state["active"]["c1_end"], _big)
    text = "".join(p.read_text(encoding="utf-8") for p in Path(r["dir"]).glob("*.md"))
    assert "Subsidi silang per kelompok" in text and "Kembali berbelanja" in text


def test_production_rollout_is_stepped_and_vouchers_only_members_still_away(data, tmp_path):
    ds, lines, info = data
    gov = {**GOV, "materiality": {"min_annual_net_rp": None}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(WB), gov, SECRET)
    eng.step(ds, lines, info, T0, _big)
    eng.step(ds, lines, info, eng.state["active"]["ladder"][0]["due"], _big)
    r = eng.step(ds, lines, info, eng.state["active"]["c1_end"], _big)
    if r.get("action") == "CONTINUE":
        st = eng.state["active"]
        eng.step(ds, lines, info, st["ladder"][-1]["due"], _big)
        r = eng.step(ds, lines, info, st["c2_end"], _big)
    assert r["decision"] == "SCALE_UP_CONTROLLED"
    p = eng.state["production"][0]
    assert p["ladder"] and not p["ladder"][0]["sent"]
    first = pd.read_csv(Path(p["ladder"][0]["run"]) / "app_team__offer_payload_RESTRICTED.csv")
    assert (first["discount_pct"] == 0).all()
    eng.step(ds, lines, info, p["ladder"][0]["due"], _big)
    step = eng.state["production"][0]["ladder"][0]
    assert step["sent"]
    v = pd.read_csv(Path(step["voucher_run"]) / "app_team__offer_payload_RESTRICTED.csv", dtype={"account_id": str})
    came = set(lines.loc[(lines["ts"] >= pd.Timestamp(step["t0"])) & (lines["ts"] < pd.Timestamp(step["due"])),
                         "account_id"].astype(str))
    assert len(v) and not set(v["account_id"]) & came and (v["valid_from"] == step["due"]).all()


def test_stage_two_voucher_starts_on_due_day_and_is_monitored(data, tmp_path):
    ds, lines, info = data
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(WB), GOV, SECRET)
    eng.step(ds, lines, info, T0, _big)
    due = eng.state["active"]["ladder"][0]["due"]
    eng.step(ds, lines, info, pd.Timestamp(due) + pd.Timedelta(days=4), _big)
    step = eng.state["active"]["ladder"][0]
    v = pd.read_csv(Path(step["run"]) / "app_team__offer_payload_RESTRICTED.csv")
    assert (v["valid_from"] == due).all()
    from hp.application.engine.exposure_check import _recipients
    rec = _recipients(eng.ctx)
    assert set(v["voucher_id"]) <= set(rec["voucher_id"])
