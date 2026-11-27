import json
import subprocess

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
