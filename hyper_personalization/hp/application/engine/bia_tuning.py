from __future__ import annotations

import pandas as pd

from hp.application import bia_backtest_service
from hp.application.engine.context import EngineContext

DEFAULT_HALF_LIFE = 30.0
RETUNE_EVERY_DAYS = 28


def _due(prev: dict | None, as_of: pd.Timestamp, every: int) -> bool:
    return prev is None or as_of >= pd.Timestamp(prev["as_of"]) + pd.Timedelta(days=every)


def current(ctx: EngineContext, lines: pd.DataFrame, as_of) -> dict:
    as_of = pd.Timestamp(as_of).normalize()
    prev = ctx.state.get("bia")
    every = int(ctx.gov.get("bia_retune_every_days") or RETUNE_EVERY_DAYS)
    if not _due(prev, as_of, every):
        return prev
    r = bia_backtest_service.run(lines, as_of)
    run = ctx.storage.new_run(as_of, "bia_backtest")
    ctx.storage.write(run, {bia_backtest_service.RESULT_FILE: r,
                            bia_backtest_service.REPORT_FILE: bia_backtest_service.report(r)})
    if r.get("available"):
        half_life = float(r["half_life_days"])
    else:
        half_life = float((prev or {}).get("half_life_days") or DEFAULT_HALF_LIFE)
    ctx.state["bia"] = {"as_of": str(as_of.date()), "available": bool(r.get("available")),
                        "half_life_days": half_life, "beats_popular": bool(r.get("beats_popular")), "run": run}
    ctx.log(as_of, "BIA_TUNED", half_life_days=half_life, available=bool(r.get("available")),
            beats_popular=bool(r.get("beats_popular")))
    return ctx.state["bia"]
