from __future__ import annotations

from hp.interfaces.web.engines.catalog import ENGINE_CATALOG, LAYERS, PHASES, STATUSES

PLATFORM_NAME = "PEPITO Decision Intelligence"


class Platform:
    def __init__(self, engines: dict):
        self.engines = engines

    def start(self) -> None:
        for app in self.engines.values():
            app.start()

    def info(self) -> dict:
        items = []
        for meta in ENGINE_CATALOG:
            app = self.engines.get(meta["id"])
            items.append({**meta, "live": app is not None, "runtime": app.summary() if app else None})
        return {"name": PLATFORM_NAME, "engines": items, "layers": LAYERS, "phases": PHASES, "statuses": STATUSES}

    def engine(self, engine_id: str):
        if engine_id not in self.engines:
            raise FileNotFoundError(f"mesin {engine_id}")
        return self.engines[engine_id]
