from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class GovernanceStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.history_path = self.path.with_name(self.path.stem + "_history.jsonl")

    def load(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, new: dict, note: str, author: str) -> dict:
        old = self.load()
        changes = {k: {"from": old.get(k), "to": v} for k, v in new.items() if old.get(k) != v}
        if not changes:
            return {"saved": False, "changes": {}}
        self.path.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        entry = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "author": author, "note": note,
                 "changes": changes}
        with self.history_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return {"saved": True, "changes": changes}

    def history(self) -> list[dict]:
        if not self.history_path.exists():
            return []
        return [json.loads(l) for l in self.history_path.read_text(encoding="utf-8").splitlines() if l.strip()][::-1]
