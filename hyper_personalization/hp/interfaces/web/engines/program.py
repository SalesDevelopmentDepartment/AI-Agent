from __future__ import annotations

import threading
import time
import traceback
from pathlib import Path

from hp.application import program_explain
from hp.infrastructure.config.json_config import load_config
from hp.interfaces.web import runs


class ProgramEngineApp:
    def __init__(self, engine_id: str, data_source, config: str, state_dir: str):
        self.engine_id = engine_id
        self.data = data_source
        self.cfg = load_config(config)
        self.state_dir = Path(state_dir)
        self.status = {"state": "loading", "message": "Menunggu data dari mesin promosi"}
        self._plan = self._audience = self._chosen = None
        self.lock = threading.Lock()

    def start(self) -> None:
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self) -> None:
        try:
            while self.data.status.get("state") not in ("computing", "ready"):
                if self.data.status.get("state") == "error":
                    raise RuntimeError(self.data.status["message"])
                time.sleep(2)
            self.status = {"state": "computing", "message": "Menghitung rencana mesin"}
            self.plan()
            self.audience()
            self.status = {"state": "ready", "message": "Siap"}
        except Exception as e:
            self.status = {"state": "error", "message": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()}

    def _args(self) -> tuple:
        d = self.data
        return d.ds, d.lines, d.info, d.as_of, self.cfg, d.governance(), d.secret

    def plan(self) -> dict:
        with self.lock:
            if self._plan is None:
                p = program_explain.plan(*self._args())
                self._chosen = p.pop("_cfg", None)
                self._plan = p
            return self._plan

    def audience(self) -> dict:
        self.plan()
        with self.lock:
            if self._audience is None:
                self._audience = program_explain.audience(*self._args(), chosen=self._chosen)
            return self._audience

    def summary(self) -> dict:
        out = {"state": self.status["state"], "message": self.status["message"], "source": self.data.source,
               "as_of": str(self.data.as_of.date()), "assume_app_consent": self.data.assume_app_consent}
        if self._plan is not None:
            cands = self._plan["candidates"] or []
            out["headline"] = {"status": self._plan["status"], "category": self._plan.get("category"),
                               "title": self._plan.get("category") or "Belum ada kategori",
                               "unit": "kategori", "candidates": len(cands),
                               "passed": len([c for c in cands if c.get("status") == "layak"]),
                               "vouchers": (self._plan.get("design_row") or {}).get("vouchers")}
        if self._audience is not None and self._audience.get("available"):
            f = {x["step"]: x["count"] for x in self._audience["funnel"]}
            out["audience"] = {"population": self._audience["funnel"][0]["count"], "eligible": f.get("Eligible"),
                               "target": f.get("Terpilih targeting (S=1)")}
        return out

    def handle(self, method: str, route: str, query: dict, body: dict):
        if method != "GET":
            raise FileNotFoundError(route)
        routes = {
            "status": lambda: {**self.status, **self.summary()},
            "plan": self.plan,
            "audience": self.audience,
            "engine": lambda: runs.engine_overview(self.state_dir),
            "run": lambda: runs.run_detail(self.state_dir, (query.get("name") or [""])[0]),
        }
        if route not in routes:
            raise FileNotFoundError(route)
        if route in ("plan", "audience") and self.status["state"] not in ("computing", "ready"):
            raise RuntimeError(self.status["message"])
        return routes[route]()
