from __future__ import annotations

import threading
import time
from pathlib import Path

from hp.application import ledger_service, nbo_service, portfolio_service
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.interfaces.cli import programs

TTL = 600
_CACHE: dict = {}
_LOCK = threading.Lock()


def storages(state_dir) -> list:
    roots = [str(state_dir)] + [programs.state_dir(n, False) for n in programs.EXTRA]
    return [FileEngineStorage(r) for r in dict.fromkeys(roots) if Path(r).is_dir()]


def _engine_rows(book: dict) -> list[dict]:
    out = []
    for e in book["engines"]:
        ex, p, rr = e["experiments"], e["production"], e["run_rate"]
        out.append({"code": e["code"], "program": e["program"], "done": ex["done"], "scaled": ex["scaled"],
                    "running": ex["running"], "projection": (ex["projection"] or {}).get("conservative_rp"),
                    "production": p["incremental_total"]["est"] if p else None,
                    "run_rate": rr["est"] if rr else None, "finance": e["finance_rp"], "cost": e["cost_rp"]})
    return out


def view(state_dir, lines, as_of, secret: bytes, gov: dict) -> dict:
    key = (str(state_dir), str(as_of), id(lines))
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
        st = storages(state_dir)
        cross = portfolio_service.cross_engine(st, lines, as_of, secret)
        cross.pop("population", None)
        book = ledger_service.build(st, cross, gov)
        nbo = nbo_service.decide(st, lines, as_of, gov)
        t = book["total"]
        out = {"as_of": str(as_of)[:10], "engines": _engine_rows(book),
               "total": {"production": (t["production"] or {}).get("incremental_total"), "run_rate": t["run_rate"],
                         "net": t["net"], "overlap": t["overlap_rp"], "finance": t["finance_rp"],
                         "days": (t["production"] or {}).get("days"), "since": (t["production"] or {}).get("since")},
               "costs_set": book["costs_set"], "finance_rows": book["finance_rows"],
               "nbo": {k: v for k, v in nbo.items() if k in ("active", "reason", "segmentation", "value", "experiments",
                                                             "explore_share", "programs")},
               "nbo_weights": [{"segment": s, "action": max(w, key=w.get), "share": max(w.values())}
                               for s, w in (nbo.get("weights") or {}).items()]}
        _CACHE.clear()
        _CACHE[key] = (time.time(), out)
        return out
