import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application.decision_engine import DecisionEngine
from hp.domain.sales.transactions import prepare_lines
from hp.domain.timing_channel import schedule as tch
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
R = tch.rules(GOV)
AS_OF = pd.Timestamp("2026-06-01")


def _lines():
    rows = []
    for d in range(0, 70, 7):
        rows.append({"account_id": "a", "txn_id": f"A{d}", "ts": pd.Timestamp("2026-03-25 18:30") + pd.Timedelta(days=d)})
    rows.append({"account_id": "b", "txn_id": "B1", "ts": pd.Timestamp("2026-05-20 10:00")})
    return pd.DataFrame(rows)


def test_habits_find_interval_and_favourite_hour():
    h = tch.habits(_lines(), ["a", "b", "c"], AS_OF)
    assert h.loc["a", "interval_days"] == 7 and h.loc["a", "hour"] == 18
    assert pd.isna(h.loc["b", "interval_days"]) and pd.isna(h.loc["c", "last_visit"])


def test_schedule_splits_arms_and_keeps_send_date_inside_validity():
    ids = [f"m{i}" for i in range(400)] + ["a"]
    pay = pd.DataFrame({"account_id": ids, "voucher_id": [f"V{i}" for i in range(len(ids))],
                        "valid_from": "2026-06-01", "valid_to": "2026-06-14", "channel": "in_app_offer"})
    accounts = pd.DataFrame({"account_id": ids, "push_opt_in": [i % 2 == 0 for i in range(len(ids))],
                             "valid_device_token": True})
    out = tch.schedule(pay, accounts, _lines(), AS_OF, "EXP-1", b"tch", R)
    assert 0.4 < (out["timing_arm"] == tch.PERSONAL).mean() < 0.6
    sd = pd.to_datetime(out["send_date"])
    assert sd.between(pd.Timestamp("2026-06-01"), pd.Timestamp("2026-06-13")).all()
    fixed = out[out["timing_arm"] == tch.FIXED]
    assert (fixed["send_hour"] == R["fixed_hour"]).all() and (fixed["send_date"] == "2026-06-01").all()
    assert set(out["channel"]) == {tch.PUSH, tch.IN_APP}
    assert "Waktu & kanal" in tch.summary_line(out)


def test_members_without_app_get_a_till_voucher():
    ids = ["p", "i", "n"]
    pay = pd.DataFrame({"account_id": ids, "voucher_id": ["V1", "V2", "V3"],
                        "valid_from": "2026-06-01", "valid_to": "2026-06-14", "channel": "in_app_offer"})
    accounts = pd.DataFrame({"account_id": ids, "push_opt_in": [True, False, False], "valid_device_token": True,
                             "app_active": [True, True, False]})
    out = tch.schedule(pay, accounts, _lines(), AS_OF, "EXP-1", b"tch", R)
    assert out.set_index("account_id")["channel"].to_dict() == {"p": tch.PUSH, "i": tch.IN_APP, "n": tch.POS}
    assert "1 sebagai voucher kasir" in tch.summary_line(out)
    assert tch.POS in R["channels"]


def test_arm_effect_compares_redemption_rates():
    pay = pd.DataFrame({"account_id": [f"m{i}" for i in range(200)],
                        "timing_arm": [tch.PERSONAL] * 100 + [tch.FIXED] * 100})
    red = [f"m{i}" for i in range(30)] + [f"m{i}" for i in range(100, 110)]
    r = tch.arm_effect(pay, red)
    assert r["arms"][tch.PERSONAL]["rate"] == 0.3 and r["arms"][tch.FIXED]["rate"] == 0.1
    assert r["ci"][0] < 0.2 < r["ci"][1]
    assert tch.arm_effect(pd.DataFrame(), [])["available"] is False


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=2500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_launch_payload_carries_schedule(data, tmp_path):
    ds, lines, info = data
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False}
    e = DecisionEngine(FileEngineStorage(tmp_path / "prm"), copy.deepcopy(BASE), gov, b"tch")
    r = e.step(ds, lines, info, AS_OF)
    assert r["action"] == "LAUNCH", r
    run = Path(e.state["active"]["plan_dir"])
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv")
    assert {"timing_arm", "send_date", "send_hour", "channel"} <= set(pay.columns)
    assert "Waktu & kanal" in (run / "management__summary.md").read_text(encoding="utf-8")


def test_push_cap_and_channel_cost():
    import pandas as pd
    from hp.domain.timing_channel import schedule as tch
    pay = pd.DataFrame({"account_id": ["a", "b", "c"], "channel": [tch.PUSH, tch.PUSH, tch.IN_APP],
                        "timing_arm": tch.FIXED})
    recent = pd.DataFrame({"account_id": ["a"] * 4 + ["b"], "channel": tch.PUSH})
    r = {**tch.DEFAULTS, "channels": {tch.PUSH: {"cost_rp": 150, "max_per_window": 4, "window_days": 28},
                                       tch.IN_APP: {"cost_rp": 0}}}
    out = tch.apply_caps(pay, recent, r)
    assert list(out["channel"]) == [tch.IN_APP, tch.PUSH, tch.IN_APP] and out["push_capped"].sum() == 1
    c = tch.channel_cost(out, r)
    assert c["total_rp"] == 150 and c["counts"][tch.IN_APP] == 2
    assert "batas push" in tch.summary_line(out)


def test_population_scope_follows_the_non_app_sample():
    from hp.application.explain_service import population_label
    from hp.infrastructure.db import pg_dataset_repository as repo
    assert [repo.population(n) for n in (0, 300, 1000)] == ["app_members", "members_sample", "all_members"]
    assert population_label({"population": "all_members"}) == "Semua member aktif"
    assert "%(non_app)s" in repo.ACCOUNTS_SQL and "%(non_app)s" in repo.LINES_SQL
    assert ">= %(non_app)s" in repo.TRAIN_LINES_SQL
