from __future__ import annotations

from hp.interfaces.web.engines import catalog
from hp.interfaces.web.progress import build, load_team

PLATFORM_NAME = "PEPITO Decision Intelligence"


class Platform:
    def __init__(self, engines: dict, activity=None, team_path=None):
        self.engines = engines
        self.activity = activity
        self.team_path = team_path

    def start(self) -> None:
        for app in self.engines.values():
            app.start()

    def info(self) -> dict:
        data = catalog.current()
        team = load_team(self.team_path)
        snap = self.activity.snapshot() if self.activity else {"available": False}
        progress, feed = build(data["engines"], snap, team)
        items = []
        for meta in data["engines"]:
            app = self.engines.get(meta["id"])
            items.append({**meta, "live": app is not None, "runtime": app.summary() if app else None,
                          "progress": progress[meta["id"]]})
        return {"name": PLATFORM_NAME, "engines": items, "layers": data["layers"], "phases": data["phases"],
                "statuses": data["statuses"], "team": {"members": team["members"], "git": snap["available"], "feed": feed},
                "catalog_error": data.get("reload_error")}

    def engine(self, engine_id: str):
        if engine_id not in self.engines:
            raise FileNotFoundError(f"mesin {engine_id}")
        return self.engines[engine_id]
