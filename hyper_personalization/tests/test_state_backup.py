import json
from types import SimpleNamespace

import pytest

from hp.application import state_backup_service as sb
from hp.infrastructure.persistence.state_mirror import LocalTree
from hp.interfaces.cli import ops_commands


def _state(root, last_step):
    root.mkdir(parents=True, exist_ok=True)
    (root / "engine_state.json").write_text(json.dumps({"last_step": last_step}), encoding="utf-8")


def test_plan_sync_copies_changed_and_removes_missing():
    copy, remove = sb.plan_sync({"a": "1", "b": "2", "c": "3"}, {"a": "1", "b": "x", "d": "4"})
    assert copy == ["b", "c"] and remove == ["d"]


def test_sync_mirrors_nested_files_and_skips_locks(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    _state(src, "2026-11-30")
    (src / "2026-11-30_plan").mkdir()
    (src / "2026-11-30_plan" / "summary.md").write_text("ok", encoding="utf-8")
    (src / "daily.lock").write_text("{}")
    (dst / "old_run").mkdir(parents=True)
    (dst / "old_run" / "x.csv").write_text("a\n1")
    out = sb.sync(LocalTree(src), LocalTree(dst))
    assert out == {"copied": 2, "removed": 1}
    assert (dst / "2026-11-30_plan" / "summary.md").read_text(encoding="utf-8") == "ok"
    assert not (dst / "old_run").exists() and not (dst / "daily.lock").exists()
    assert sb.sync(LocalTree(src), LocalTree(dst)) == {"copied": 0, "removed": 0}


def test_include_limits_the_ops_mirror_to_the_run_log(tmp_path):
    ops = tmp_path / "ops"
    (ops / "alerts").mkdir(parents=True)
    (ops / "runs.jsonl").write_text("{}\n")
    (ops / "alerts" / "2026-11-30.jsonl").write_text("{}\n")
    assert list(LocalTree(ops, include={"runs.jsonl"}).hashes()) == ["runs.jsonl"]


class FakeCon:
    def commit(self):
        pass

    def close(self):
        pass


def _wire(monkeypatch, remote_root):
    monkeypatch.setattr(ops_commands, "pg_connect", lambda readonly=False: FakeCon())
    monkeypatch.setattr(ops_commands, "PgFileStore", lambda con, name: LocalTree(remote_root / name))


def test_backup_then_restore_rebuilds_a_lost_engine_folder(tmp_path, monkeypatch):
    remote = tmp_path / "pg"
    _wire(monkeypatch, remote)
    a = SimpleNamespace(state=str(tmp_path / "engine"), ops=str(tmp_path / "ops"))
    _state(tmp_path / "engine", "2026-11-30")
    (tmp_path / "ops").mkdir()
    (tmp_path / "ops" / "runs.jsonl").write_text('{"ok": true}\n')
    assert ops_commands.backup_state(a)["promotion"]["copied"] == 1
    for f in (tmp_path / "engine").iterdir():
        f.unlink()
    out = ops_commands.restore_state(a)
    assert out["promotion"]["copied"] == 1
    assert json.loads((tmp_path / "engine" / "engine_state.json").read_text())["last_step"] == "2026-11-30"


def test_restore_refuses_to_overwrite_a_newer_local_state(tmp_path, monkeypatch):
    remote = tmp_path / "pg"
    _wire(monkeypatch, remote)
    _state(remote / "promotion", "2026-11-29")
    _state(tmp_path / "engine", "2026-11-30")
    a = SimpleNamespace(state=str(tmp_path / "engine"), ops=str(tmp_path / "ops"))
    with pytest.raises(sb.NewerLocalState):
        ops_commands.restore_state(a)
    assert json.loads((tmp_path / "engine" / "engine_state.json").read_text())["last_step"] == "2026-11-30"
    ops_commands.restore_state(a, force=True)
    assert json.loads((tmp_path / "engine" / "engine_state.json").read_text())["last_step"] == "2026-11-29"


def test_daily_backs_up_engine_state_after_the_engine_step(tmp_path, monkeypatch):
    remote = tmp_path / "pg"
    _wire(monkeypatch, remote)
    state = tmp_path / "engine"
    _state(state, "2026-11-30")
    a = SimpleNamespace(as_of="2026-11-30", state=str(state), ops=str(tmp_path / "ops"), skip_sync=True,
                        skip_refresh=True, force=False, digest=False, config="c", governance="g", activation="x",
                        assume_app_consent=True, source="pg", data=None, skip_backup=False)
    ops_commands.cmd_daily(a)
    run = json.loads((tmp_path / "ops" / "runs.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert [s["step"] for s in run["steps"]] == ["engine", "backup_state"] and run["ok"]
    assert (remote / "promotion" / "engine_state.json").exists() and (remote / "ops" / "runs.jsonl").exists()
