import json

import pandas as pd

from hp.application.simulation_service import daily_row
from hp.infrastructure.simulation import files
from hp.interfaces.web import proof_view


def _outcomes():
    return pd.DataFrame({
        "experiment_id": ["E1", "E1", "E1", "E2"], "category": ["SUSU", "SUSU", "SUSU", "ROTI"],
        "valid_from": pd.to_datetime(["2026-11-01"] * 3 + ["2026-11-20"]),
        "delivered": [True, True, True, False], "viewed": [True, True, False, False],
        "redeemed": [True, True, False, False], "incremental": [True, False, False, False],
        "subsidized": [False, True, False, False], "discount_rp": [1000.0, 800.0, 0.0, 0.0],
        "contribution_delta": [5000.0, -800.0, 0.0, 0.0],
        "event_ts": pd.to_datetime(["2026-11-03", "2026-11-25", None, None]),
    })


def test_daily_row_counts_only_events_before_as_of():
    row = daily_row(_outcomes(), "2026-11-10", "dasar")
    assert row["vouchers"] == 4 and row["viewed"] == 2
    assert row["incremental"] == 1 and row["subsidized"] == 0
    assert row["contribution_delta_rp"] == 5000.0 and row["discount_rp"] == 1000.0
    e1 = next(e for e in row["experiments"] if e["experiment_id"] == "E1")
    assert e1["category"] == "SUSU" and e1["vouchers"] == 3
    later = daily_row(_outcomes(), "2026-11-30", "dasar")
    assert later["subsidized"] == 1 and later["contribution_delta_rp"] == 4200.0


def test_daily_row_without_vouchers():
    row = daily_row(pd.DataFrame(), "2026-11-10", "nol")
    assert row["vouchers"] == 0 and row["experiments"] == [] and row["label"] == "SIMULASI"


def test_ledger_replaces_same_day_and_sorts(tmp_path):
    files.append_ledger(tmp_path, {"as_of": "2026-11-02", "vouchers": 1})
    files.append_ledger(tmp_path, {"as_of": "2026-11-01", "vouchers": 5})
    files.append_ledger(tmp_path, {"as_of": "2026-11-02", "vouchers": 9})
    rows = files.load_ledger(tmp_path)
    assert [r["as_of"] for r in rows] == ["2026-11-01", "2026-11-02"] and rows[1]["vouchers"] == 9


def test_proof_view_reads_report_ledger_and_safe_events(tmp_path):
    proof_dir, sim = tmp_path / "proof", tmp_path / "sim"
    assert proof_view.view(proof_dir, sim) == {"proof": {"available": False, "dir": str(proof_dir)},
                                               "daily": {"available": False, "dir": str(sim)}}
    proof_dir.mkdir()
    (proof_dir / proof_view.PROOF_FILE).write_text(json.dumps({"scenarios": {}}), encoding="utf-8")
    (proof_dir / proof_view.REPORT_FILE).write_text("# Laporan", encoding="utf-8")
    files.mark(sim)
    files.append_ledger(sim, daily_row(_outcomes(), "2026-11-10", "dasar"))
    state = {"status": "RUNNING", "last_step": "2026-11-10",
             "active": {"experiment_id": "E1", "category": "SUSU", "secret_field": "x"},
             "history": [{"date": "2026-11-01", "event": "LAUNCH", "experiment_id": "E1", "accounts": [1, 2]},
                         {"date": "2026-11-02", "event": "DATA_STALE", "lag_days": 2},
                         {"date": "2026-11-09", "event": "DECISION", "experiment_id": "E1", "decision": "STOP_NEGLIGIBLE"}]}
    (sim / proof_view.STATE_FILE).write_text(json.dumps(state), encoding="utf-8")
    v = proof_view.view(proof_dir, sim)
    assert v["proof"]["available"] and v["proof"]["report"] == "# Laporan"
    d = v["daily"]
    assert d["marked"] and d["rows"][0]["incremental"] == 1
    assert "secret_field" not in d["active"]
    assert [e["event"] for e in d["events"]] == ["LAUNCH", "DECISION"]
    assert "accounts" not in d["events"][0]
