from __future__ import annotations

import gc
import time
from collections import Counter

import pandas as pd

from hp.application import dataset_service
from hp.application.sim_world import stock_days


def days(start, end, every_days: int) -> pd.DatetimeIndex:
    return pd.date_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize(), freq=f"{int(every_days)}D")


def run(world, engines: list[tuple[str, object]], ds: dict, lines: pd.DataFrame, info: dict, start, end,
        every_days: int = 7, on_day=None) -> dict:
    actions: dict[str, Counter] = {name: Counter() for name, _ in engines}
    slowest = (None, 0.0)
    pairs = stock_days.ranged(ds) if ds.get(stock_days.HISTORY) is not None else None
    for day in days(start, end, every_days):
        dataset_service.clear_caches()
        gc.collect()
        t = time.time()
        seen = world.augment(lines[lines["date"] < day], day)
        today = world.apply_consent(stock_days.for_day(ds, day, pairs), day)
        out = {}
        for name, engine in engines:
            r = engine.step(today, seen, info, day)
            actions[name][r.get("action")] += 1
            out[name] = {"action": r.get("action"), "status": engine.state.get("status")}
        sec = time.time() - t
        if sec > slowest[1]:
            slowest = (str(day.date()), sec)
        if on_day:
            on_day(day, sec, out)
    return {"start": str(pd.Timestamp(start).date()), "end": str(pd.Timestamp(end).date()),
            "every_days": int(every_days), "actions": {k: dict(v) for k, v in actions.items()},
            "status": {name: e.state.get("status") for name, e in engines},
            "slowest_day": {"date": slowest[0], "seconds": round(slowest[1], 1)}}
