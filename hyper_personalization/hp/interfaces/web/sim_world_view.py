from __future__ import annotations

from pathlib import Path

from hp.application.sim_world import read_model

ORDER = ("nol", "pesimis", "dasar", "optimis", "batas_atas")


def _band(world: dict) -> list[dict]:
    return [{"date": d["date"], "net": d["total"]["true_net_rp"], "cost": d["total"]["cost_rp"],
             "contribution": d["total"]["inc_contribution_rp"]} for d in world.get("timeline", [])]


class SimWorldApp:
    def __init__(self, root: str = read_model.ROOT):
        self.root = Path(root)

    def start(self) -> None:
        return None

    def _names(self) -> list[str]:
        names = read_model.scenarios(self.root)
        return sorted(names, key=lambda n: (ORDER.index(n) if n in ORDER else len(ORDER), n))

    def _world(self, scenario: str | None) -> dict:
        names = self._names()
        if not names:
            raise FileNotFoundError("dunia simulasi belum dibangun")
        name = scenario if scenario in names else ("dasar" if "dasar" in names else names[0])
        w = read_model.load(name, self.root)
        if w is None:
            raise FileNotFoundError(f"skenario {name}")
        return w

    def scenarios(self) -> dict:
        out = []
        for n in self._names():
            w = read_model.load(n, self.root) or {}
            out.append({"name": n, "label": w.get("scenario_label", n), "as_of": w.get("as_of"),
                        "generated_at": w.get("generated_at"), "series": _band(w)})
        return {"label": read_model.LABEL, "available": bool(out), "scenarios": out}

    def members(self, scenario: str | None) -> dict:
        w = self._world(scenario)
        m = read_model.load_members(w["scenario"], self.root) or {"members": []}
        return {"label": read_model.LABEL, "scenario": w["scenario"], "members": m.get("members", [])}

    def handle(self, method: str, route: str, query: dict, body: dict | None = None):
        if method != "GET":
            raise FileNotFoundError(route)
        sc = (query.get("scenario") or [None])[0] if isinstance(query.get("scenario"), list) else query.get("scenario")
        routes = {"scenarios": self.scenarios, "world": lambda: self._world(sc), "members": lambda: self.members(sc)}
        if route not in routes:
            raise FileNotFoundError(route)
        return routes[route]()
