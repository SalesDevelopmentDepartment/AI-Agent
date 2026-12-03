from __future__ import annotations

import pandas as pd

from pathlib import Path

from hp.application import bia_backtest_service
from hp.application.action_pack_service import SUMMARY
from hp.application.engine.context import EngineContext
from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.recommendation import bia_holdout

BIA_FILE = "app_team__buy_it_again_RESTRICTED.csv"
BIA_ASSIGN = "data_science__bia_assignment_RESTRICTED.csv"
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


def split_holdout(ctx: EngineContext, files: dict) -> dict:
    bia = files.get(BIA_FILE)
    share = float(ctx.gov.get("bia_holdout_share") or 0.0)
    if bia is None or bia.empty or share <= 0:
        return files
    hold = hmac_uniform(bia["account_id"].astype(str).to_numpy(), ctx.secret, "bia|holdout") < share
    files[BIA_ASSIGN] = bia.assign(shown=~hold)
    files[BIA_FILE] = bia[~hold]
    files[SUMMARY] += (f"- **Buy It Again holdout**: {int(hold.sum()):,} account ({share:.0%}) sengaja tidak diberi "
                       "rekomendasi Buy It Again untuk mengukur nilainya.\n")
    return files


def holdout_report(ctx: EngineContext, lines, a: dict, stage: int) -> list[str]:
    parts = []
    for run, t0 in ((a.get("plan_dir"), a.get("t0_c1")), (a.get("cohort2_dir") if stage == 2 else None, a.get("t0_c2"))):
        p = Path(run) / BIA_ASSIGN if run else None
        if p is not None and p.is_file():
            parts.append(pd.read_csv(p, dtype={"account_id": "string", "sku": "string"}))
    if not parts:
        return bia_holdout.lines_md({})
    end = pd.Timestamp(a["c1_end"] if stage == 1 else a["c2_end"])
    t0 = pd.Timestamp(a["t0_c1"])
    return bia_holdout.lines_md(bia_holdout.effect(lines, pd.concat(parts, ignore_index=True), t0, end))
