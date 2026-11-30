import json
from types import SimpleNamespace

import pandas as pd
import pytest

from hp.application import ops_service
from hp.infrastructure.ops.notifier import Notifier
from hp.infrastructure.ops.run_lock import AlreadyRunning, RunLock
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.interfaces.cli import ops_commands


def test_failed_step_stops_the_pipeline_and_raises_an_alert():
    calls = []

    def boom():
        raise RuntimeError("koneksi ditolak")

    run = ops_service.run_steps([("sync_member", lambda: calls.append("a") or {"rows": 1}), ("refresh_tables", boom),
                                 ("engine", lambda: calls.append("c"))], log=lambda r: None)
    assert not run["ok"] and calls == ["a"] and [s["status"] for s in run["steps"]] == ["ok", "failed"]
    al = ops_service.alerts(run, [])
    assert al[0]["level"] == "error" and "refresh_tables" in al[0]["title"] and "koneksi ditolak" in al[0]["body"]


def test_only_severe_engine_events_become_alerts_and_digest_lists_decisions():
    run = {"steps": [{"step": "engine", "status": "ok", "seconds": 3.0}]}
    events = [{"date": "2026-11-30", "event": "DATA_STALE", "lag_days": 3},
              {"date": "2026-11-30", "event": "DECISION", "decision": "STOP_NEGATIVE", "experiment_id": "E1"},
              {"date": "2026-11-30", "event": "DECISION", "decision": "SCALE_UP_CONTROLLED", "experiment_id": "E2"},
              {"date": "2026-11-30", "event": "DRIFT_CHECK", "level": "stabil"}]
    al = ops_service.alerts(run, events)
    assert len(al) == 2 and "terlambat" in al[0]["title"] and "STOP_NEGATIVE" in al[1]["title"]
    d = ops_service.digest(run, events, "2026-11-30")
    assert "SCALE_UP_CONTROLLED" in d["body"] and "DRIFT_CHECK" not in d["body"] and "engine ok" in d["body"]


def test_run_lock_blocks_a_second_run_and_clears_stale_locks(tmp_path):
    lock = tmp_path / "daily.lock"
    with RunLock(lock):
        with pytest.raises(AlreadyRunning):
            with RunLock(lock):
                pass
    assert not lock.exists()
    lock.write_text("{}")
    with RunLock(lock, stale_hours=0):
        assert lock.exists()


def test_notifier_writes_outbox_and_uses_configured_channels(tmp_path):
    posted, mails = [], []

    class FakeSmtp:
        def __init__(self, host, port, timeout):
            self.host = host

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def send_message(self, msg):
            mails.append(msg["To"])

    quiet = Notifier(tmp_path / "a", env={})
    assert quiet.channels() == ["outbox"] and quiet.send({"title": "t", "body": "b"}) == {"outbox": "ok"}
    env = {"HP_ALERT_WEBHOOK": "https://chat.example/hook", "HP_SMTP_HOST": "mail.local", "HP_ALERT_EMAIL_TO": "tim@x"}
    n = Notifier(tmp_path / "b", env=env, post=lambda url, payload: posted.append((url, payload)), smtp=FakeSmtp)
    sent = n.send({"title": "Data terlambat", "body": "lag 3 hari"})
    assert sent == {"outbox": "ok", "webhook": "ok", "email": "ok"}
    assert posted[0][1]["text"].startswith("[PEPITO HP] Data terlambat") and mails == ["tim@x"]
    failing = Notifier(tmp_path / "c", env=env, post=lambda *a: (_ for _ in ()).throw(OSError("down")), smtp=FakeSmtp)
    assert failing.send({"title": "x"})["webhook"].startswith("gagal")
    rows = (tmp_path / "b").glob("*.jsonl")
    assert json.loads(next(rows).read_text(encoding="utf-8").splitlines()[0])["title"] == "Data terlambat"


def test_daily_skips_engine_when_today_already_ran_and_logs_the_run(tmp_path, monkeypatch):
    state = tmp_path / "engine"
    state.mkdir()
    FileEngineStorage(state).save_state({"status": "IDLE", "history": [], "last_step": "2026-11-30"})
    monkeypatch.setattr(ops_commands, "load_source", lambda a: pytest.fail("data tidak boleh dimuat ulang"))
    a = SimpleNamespace(as_of="2026-11-30", state=str(state), ops=str(tmp_path / "ops"), skip_sync=True,
                        skip_refresh=True, force=False, digest=True, config="config/pilot_config.json",
                        governance="config/governance.json", activation="config/activation.json",
                        assume_app_consent=False, source="pg", data=None)
    ops_commands.cmd_daily(a)
    run = json.loads((tmp_path / "ops" / ops_commands.RUNS_FILE).read_text(encoding="utf-8").splitlines()[-1])
    assert run["ok"] and run["steps"][0]["status"] == "skipped" and run["alerts"] == []
    outbox = list((tmp_path / "ops" / "alerts").glob("*.jsonl"))
    assert outbox and "Ringkasan harian" in outbox[0].read_text(encoding="utf-8")
    assert not (tmp_path / "ops" / "daily.lock").exists() and pd.Timestamp(run["as_of"]) == pd.Timestamp("2026-11-30")
