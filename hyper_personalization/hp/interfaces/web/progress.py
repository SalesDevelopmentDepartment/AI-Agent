from __future__ import annotations

import json
import re
from pathlib import Path

TAG = re.compile(r"^\[([A-Z0-9]{3})\]\s*(.*)$")
MERGE = re.compile(r"^Merge pull request #(\d+) from \S+?/(modul/[a-z0-9-]+)")
SQUASH = re.compile(r"\s*\(#(\d+)\)$")


def branch_name(meta: dict) -> str:
    return f"modul/{meta['code'].lower()}-{meta['id'].replace('_', '-')}"


def load_team(path: str | Path | None) -> dict:
    if not path or not Path(path).is_file():
        return {"members": [], "assignments": {}}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError:
        return {"members": [], "assignments": {}}
    return {"members": data.get("members", []), "assignments": data.get("assignments", {})}


def editor_ips(team: dict) -> frozenset:
    return frozenset(m["ip"] for m in team["members"] if m.get("ip"))


def _classify(subject: str, by_code: dict, by_branch: dict) -> tuple[dict | None, str, str | None]:
    m = MERGE.match(subject)
    if m:
        meta = by_branch.get(m.group(2))
        return meta, f"PR #{m.group(1)} digabung ke main", m.group(1)
    m = TAG.match(subject)
    if m:
        text = m.group(2)
        pr = SQUASH.search(text)
        return by_code.get(m.group(1)), SQUASH.sub("", text), pr.group(1) if pr else None
    return None, subject, None


def build(catalog: list[dict], snap: dict, team: dict) -> tuple[dict, list[dict]]:
    order = {mem.get("name"): i + 1 for i, mem in enumerate(team["members"])}
    by_code = {m["code"]: m for m in catalog}
    by_branch = {branch_name(m): m for m in catalog}
    progress = {m["id"]: {"branch": branch_name(m), "owner": team["assignments"].get(m["id"], ""),
                          "owner_no": order.get(team["assignments"].get(m["id"]), 0), "ahead": 0,
                          "active": False, "authors": [], "last": None, "history": []} for m in catalog}
    feed = []
    for c in snap.get("main", []):
        meta, text, pr = _classify(c["subject"], by_code, by_branch)
        if not meta:
            continue
        item = {**c, "text": text, "pr": pr, "where": "main", "module": meta["id"], "code": meta["code"]}
        progress[meta["id"]]["history"].append(item)
        feed.append(item)
    for name, br in snap.get("branches", {}).items():
        meta = by_branch.get(name)
        if not meta or not br["ahead"]:
            continue
        p = progress[meta["id"]]
        p.update(ahead=br["ahead"], active=True, authors=br["authors"], last=br["commits"][0]["at"])
        for c in br["commits"]:
            feed.append({**c, "text": TAG.sub(r"\2", c["subject"]), "pr": None, "where": name,
                         "module": meta["id"], "code": meta["code"]})
    for p in progress.values():
        p["history"] = p["history"][:8]
        if not p["last"] and p["history"]:
            p["last"] = p["history"][0]["at"]
    feed.sort(key=lambda x: x["at"], reverse=True)
    return progress, feed[:15]
