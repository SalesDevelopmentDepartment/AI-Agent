from __future__ import annotations

import hashlib
import json

STATE_FILE = "engine_state.json"


class NewerLocalState(Exception):
    pass


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def plan_sync(source: dict[str, str], target: dict[str, str]) -> tuple[list[str], list[str]]:
    copy = sorted(p for p, h in source.items() if target.get(p) != h)
    remove = sorted(p for p in target if p not in source)
    return copy, remove


def sync(source, target) -> dict:
    copy, remove = plan_sync(source.hashes(), target.hashes())
    for p in copy:
        target.write(p, source.read(p))
    if remove:
        target.remove(remove)
    return {"copied": len(copy), "removed": len(remove)}


def _last_step(store) -> str | None:
    if STATE_FILE not in store.hashes():
        return None
    return json.loads(store.read(STATE_FILE).decode("utf-8")).get("last_step")


def guard_restore(local, remote) -> None:
    mine, theirs = _last_step(local), _last_step(remote)
    if mine and (not theirs or mine > theirs):
        raise NewerLocalState(f"Status lokal ({mine}) lebih baru dari cadangan ({theirs or 'kosong'}); "
                              "restore dibatalkan. Pakai --force bila memang ingin menimpa.")
