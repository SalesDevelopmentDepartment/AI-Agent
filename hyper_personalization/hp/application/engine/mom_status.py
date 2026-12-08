from __future__ import annotations

import pandas as pd

from hp.application import mom_service, ppi_service
from hp.application.engine.context import EngineContext
from hp.application.engine.ppi_status import MODELS


def record(ctx: EngineContext, lines: pd.DataFrame, as_of) -> None:
    r = mom_service.rules(ctx.gov)
    if not r["enabled"]:
        return
    ctx.state.setdefault("mom", {})["summary"] = mom_service.summary(lines, as_of, r)


def report(ctx: EngineContext, a: dict) -> list[str]:
    if not mom_service.rules(ctx.gov)["enabled"]:
        return []
    out = ["", "## Misi belanja (MOM)", ""]
    s = (ctx.state.get("mom") or {}).get("summary") or {}
    if s.get("available"):
        out.append(f"- {s['k']} misi dari {s['trips']:,} transaksi: ".replace(",", ".")
                   + ", ".join(f"{m['mission']} {m['share']:.0%}" for m in s["missions"]) + ".")
    elif s:
        out.append("- Tidur: transaksi member belum cukup untuk dikelompokkan.")
    for k, name in MODELS:
        x = ppi_service.summary((a.get("ml") or {}).get(k), "mom")
        if x:
            out.append(f"- {name}: {x}.")
    return out if len(out) > 3 else []
