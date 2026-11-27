from __future__ import annotations

import importlib
import threading
from pathlib import Path

from hp.interfaces.web.engines.catalog import actions, assurance, builder, experience, insight, intelligence, layers
from hp.interfaces.web.engines.catalog import orchestration
from hp.interfaces.web.engines.catalog.layers import LAYERS, PHASES, STATUSES

PARTS = [intelligence, actions, orchestration, experience, insight, assurance]
ENGINE_CATALOG = [m for part in PARTS for m in part.MODULES]

_DIR = Path(__file__).resolve().parent
_lock = threading.Lock()
_state = {"stamp": None, "data": {"engines": ENGINE_CATALOG, "layers": LAYERS, "phases": PHASES, "statuses": STATUSES}}


def _stamp() -> tuple:
    return tuple(sorted((p.name, p.stat().st_mtime_ns) for p in _DIR.glob("*.py")))


def current() -> dict:
    with _lock:
        stamp = _stamp()
        if _state["stamp"] is None:
            _state["stamp"] = stamp
        elif stamp != _state["stamp"]:
            try:
                importlib.reload(builder)
                lay = importlib.reload(layers)
                parts = [importlib.reload(p) for p in PARTS]
                _state["data"] = {"engines": [m for p in parts for m in p.MODULES], "layers": lay.LAYERS,
                                  "phases": lay.PHASES, "statuses": lay.STATUSES}
            except Exception as e:
                _state["data"] = {**_state["data"], "reload_error": f"{type(e).__name__}: {e}"}
            _state["stamp"] = stamp
        return _state["data"]


__all__ = ["ENGINE_CATALOG", "LAYERS", "PHASES", "STATUSES", "current"]
