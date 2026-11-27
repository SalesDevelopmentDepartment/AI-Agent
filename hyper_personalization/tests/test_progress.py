import json
import subprocess
from pathlib import Path

import pytest

from hp.infrastructure.vcs.git_activity import GitActivity
from hp.interfaces.web.engines import catalog
from hp.interfaces.web.engines.catalog import ENGINE_CATALOG
from hp.interfaces.web.progress import branch_name, build, load_team

HLD = next(m for m in ENGINE_CATALOG if m["id"] == "holdout")


def test_branch_names_are_unique_and_follow_convention():
    names = [branch_name(m) for m in ENGINE_CATALOG]
    assert len(names) == len(set(names))
    assert branch_name(HLD) == "modul/hld-holdout"


def test_build_maps_tagged_commits_merges_and_open_branches():
    snap = {"available": True,
            "main": [{"sha": "a1", "by": "A", "at": "2026-11-20T10:00:00+07:00", "subject": "Merge pull request #7 from Org/modul/hld-holdout"},
                     {"sha": "a2", "by": "A", "at": "2026-11-19T10:00:00+07:00", "subject": "[HLD] Evaluasi holdout (#6)"},
                     {"sha": "a3", "by": "A", "at": "2026-11-18T10:00:00+07:00", "subject": "Rapikan README"}],
            "branches": {"modul/exl-exposure": {"ahead": 2, "authors": ["B"], "commits": [
                {"sha": "b1", "by": "B", "at": "2026-11-21T09:00:00+07:00", "subject": "[EXL] Baca exposure"},
                {"sha": "b2", "by": "B", "at": "2026-11-20T09:00:00+07:00", "subject": "[EXL] Skema log"}]}}}
    team = {"members": [], "assignments": {"holdout": "A"}}
    progress, feed = build(ENGINE_CATALOG, snap, team)
    hld, exl = progress["holdout"], progress["exposure"]
    assert hld["owner"] == "A" and not hld["active"] and [h["pr"] for h in hld["history"]] == ["7", "6"]
    assert hld["history"][1]["text"] == "Evaluasi holdout"
    assert exl["active"] and exl["ahead"] == 2 and exl["authors"] == ["B"]
    assert feed[0]["module"] == "exposure" and feed[0]["text"] == "Baca exposure"
    assert all(x["module"] for x in feed) and len(feed) == 4


def test_load_team_tolerates_missing_file(tmp_path):
    assert load_team(tmp_path / "x.json") == {"members": [], "assignments": {}}
    p = tmp_path / "team.json"
    p.write_text(json.dumps({"assignments": {"holdout": "A"}}), encoding="utf-8")
    assert load_team(p)["assignments"] == {"holdout": "A"}


def _run(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def test_git_activity_reads_main_and_module_branches(tmp_path):
    try:
        _run(tmp_path, "init", "-q", "-b", "main")
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git tidak tersedia")
    for k, v in {"user.name": "A", "user.email": "a@example.com", "commit.gpgsign": "false"}.items():
        _run(tmp_path, "config", k, v)
    _run(tmp_path, "commit", "-q", "--allow-empty", "-m", "[HLD] Awal")
    _run(tmp_path, "checkout", "-q", "-b", "modul/exl-exposure")
    _run(tmp_path, "commit", "-q", "--allow-empty", "-m", "[EXL] Baca exposure")
    _run(tmp_path, "update-ref", "refs/remotes/origin/main", "main")
    _run(tmp_path, "update-ref", "refs/remotes/origin/modul/exl-exposure", "modul/exl-exposure")
    snap = GitActivity(tmp_path, fetch_every=10 ** 9).snapshot()
    assert snap["available"] and snap["main"][0]["subject"] == "[HLD] Awal"
    assert snap["branches"]["modul/exl-exposure"]["ahead"] == 1


def test_catalog_current_returns_modules():
    data = catalog.current()
    assert len(data["engines"]) == len(ENGINE_CATALOG) and data["layers"]


def test_program_docs_are_in_sync_with_catalog():
    from pathlib import Path
    from hp.interfaces.cli.program_doc import OUT, render
    root = Path(__file__).resolve().parents[1]
    stale = [name for name, text in render(root / "config/team.json").items()
             if not (root / OUT / name).is_file() or (root / OUT / name).read_text(encoding="utf-8") != text]
    assert not stale, f"jalankan python -m hp docs: {stale}"


def test_every_module_has_an_owner():
    from pathlib import Path
    team = load_team(Path(__file__).resolve().parents[1] / "config/team.json")
    names = {m["name"] for m in team["members"]}
    assert set(team["assignments"]) == {m["id"] for m in ENGINE_CATALOG}
    assert set(team["assignments"].values()) <= names


HOOK = Path(__file__).resolve().parents[2] / ".githooks" / "commit-msg"


def _hook(tmp_path, branch, message):
    try:
        _run(tmp_path, "init", "-q", "-b", branch)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git tidak tersedia")
    msg = tmp_path / "MSG"
    msg.write_text(message + "\n", encoding="utf-8")
    try:
        return subprocess.run(["sh", str(HOOK), str(msg)], cwd=tmp_path, capture_output=True, text=True).returncode
    except OSError:
        pytest.skip("sh tidak tersedia")


@pytest.mark.parametrize("branch,message,ok", [
    ("modul/hld-holdout", "[HLD] Evaluasi holdout", True),
    ("modul/hld-holdout", "Evaluasi holdout", False),
    ("modul/hld-holdout", "[EXL] Salah kode", False),
    ("modul/c36-c360", "[C36] Pemetaan consent", True),
    ("modul/hld-holdout", "Merge remote-tracking branch 'origin/main'", True),
    ("main", "Perbaikan README", True),
])
def test_commit_msg_hook_requires_module_code_on_module_branches(tmp_path, branch, message, ok):
    assert HOOK.is_file()
    assert (_hook(tmp_path, branch, message) == 0) is ok


def test_auto_pull_fast_forwards_clean_main_only(tmp_path):
    remote, server, dev = tmp_path / "remote.git", tmp_path / "server", tmp_path / "dev"
    try:
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git tidak tersedia")
    for repo in (server, dev):
        subprocess.run(["git", "clone", "-q", str(remote), str(repo)], check=True, capture_output=True)
        for k, v in {"user.name": "A", "user.email": "a@example.com", "commit.gpgsign": "false", "core.hooksPath": "nohooks"}.items():
            _run(repo, "config", k, v)
    (dev / "f.txt").write_text("1", encoding="utf-8")
    _run(dev, "add", "f.txt")
    _run(dev, "commit", "-q", "-m", "[HLD] Awal")
    _run(dev, "push", "-q", "origin", "HEAD:main")
    _run(server, "fetch", "-q", "origin")
    _run(server, "checkout", "-q", "-B", "main", "origin/main")
    (dev / "f.txt").write_text("2", encoding="utf-8")
    _run(dev, "commit", "-q", "-am", "[HLD] Lanjut")
    _run(dev, "push", "-q", "origin", "HEAD:main")
    assert GitActivity(server).sync()["pulled"] is False
    result = GitActivity(server, auto_pull=True).sync()
    assert result["pulled"] is True and (server / "f.txt").read_text(encoding="utf-8") == "2"
    (dev / "f.txt").write_text("3", encoding="utf-8")
    _run(dev, "commit", "-q", "-am", "[HLD] Lagi")
    _run(dev, "push", "-q", "origin", "HEAD:main")
    (server / "f.txt").write_text("lokal", encoding="utf-8")
    result = GitActivity(server, auto_pull=True).sync()
    assert result["pulled"] is False and "bentrok" in result["note"]
    assert (server / "f.txt").read_text(encoding="utf-8") == "lokal"
    _run(server, "checkout", "-q", "--", "f.txt")
    assert GitActivity(server, auto_pull=True).sync()["pulled"] is True
    (dev / "h.txt").write_text("1", encoding="utf-8")
    _run(dev, "add", "h.txt")
    _run(dev, "commit", "-q", "-m", "[HLD] Lain")
    _run(dev, "push", "-q", "origin", "HEAD:main")
    (server / "f.txt").write_text("governance lokal", encoding="utf-8")
    result = GitActivity(server, auto_pull=True).sync()
    assert result["pulled"] is True and (server / "h.txt").is_file()
    assert (server / "f.txt").read_text(encoding="utf-8") == "governance lokal"


PRE_PUSH = Path(__file__).resolve().parents[2] / ".githooks" / "pre-push"


@pytest.mark.parametrize("remote_ref,env,ok", [
    ("refs/heads/main", {}, False),
    ("refs/heads/modul/hld-holdout", {}, True),
    ("refs/heads/main", {"HP_ALLOW_MAIN_PUSH": "1"}, True),
])
def test_pre_push_hook_blocks_direct_push_to_main(remote_ref, env, ok):
    import os
    try:
        r = subprocess.run(["sh", str(PRE_PUSH), "origin", "url"], input=f"refs/heads/x 1 {remote_ref} 0\n",
                           capture_output=True, text=True, env={**os.environ, **env})
    except OSError:
        pytest.skip("sh tidak tersedia")
    assert (r.returncode == 0) is ok
