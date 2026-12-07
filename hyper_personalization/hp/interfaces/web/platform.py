from __future__ import annotations

from hp.interfaces.web.engines import catalog
from hp.interfaces.web.program_doc import module_markdown, overview_markdown
from hp.interfaces.web.progress import build, editor_ips, load_team

PLATFORM_NAME = "PEPITO Decision Intelligence"


class Platform:
    def __init__(self, engines: dict, activity=None, team_path=None, sim=None, retired=(), actions=()):
        self.engines = engines
        self.retired = sorted(retired)
        self.actions = [a for a in actions if a not in self.retired]
        self.sim = sim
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
        members = [{k: v for k, v in m.items() if k != "ip"} for m in team["members"]]
        items = []
        for meta in data["engines"]:
            app = self.engines.get(meta["id"])
            items.append({**meta, "live": app is not None, "runtime": app.summary() if app else None,
                          "progress": progress[meta["id"]]})
        return {"name": PLATFORM_NAME, "engines": items, "sim_world": self.sim is not None, "retired": self.retired, "actions": self.actions,
                "layers": data["layers"], "phases": data["phases"],
                "statuses": data["statuses"], "team": {"members": members, "git": snap["available"], "feed": feed,
                         "sync": getattr(self.activity, "last_sync", None)},
                "catalog_error": data.get("reload_error")}

    def doc(self, parts: list[str]) -> dict:
        if parts == ["program"]:
            return {"title": "Program Hyper-Personalization PEPITO", "markdown": overview_markdown(self.team_path)}
        if len(parts) == 2 and parts[0] == "module":
            meta = next((e for e in catalog.current()["engines"] if e["id"] == parts[1]), None)
            if meta is None:
                raise FileNotFoundError(f"modul {parts[1]}")
            return {"title": f"{meta['code']} · {meta['name']}", "markdown": module_markdown(parts[1], self.team_path)}
        raise FileNotFoundError("/".join(parts))

    def author_for(self, ip: str) -> str | None:
        return next((m.get("name") for m in load_team(self.team_path)["members"] if m.get("ip") == ip), None)

    def editors(self) -> frozenset:
        return editor_ips(load_team(self.team_path))

    def engine(self, engine_id: str):
        if engine_id not in self.engines:
            raise FileNotFoundError(f"mesin {engine_id}")
        return self.engines[engine_id]
