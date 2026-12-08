from __future__ import annotations

import pandas as pd

from hp.application import lco_service, ppi_service
from hp.application.engine.context import EngineContext
from hp.application.engine.ppi_status import MODELS
from hp.domain.experiment.estimation import stratum_effect
from hp.domain.lifecycle import stage

MIN_ARM = 30
Z95 = 1.96


def rules(ctx: EngineContext) -> dict:
    return lco_service.rules(ctx.gov)


def record(ctx: EngineContext, lines: pd.DataFrame, as_of) -> None:
    r = rules(ctx)
    if not r["enabled"]:
        return
    s = lco_service.summary(lines, as_of, r)
    ctx.state.setdefault("lco", {})["summary"] = {k: v for k, v in s.items() if k != "transitions"}


def stage_column(ctx: EngineContext, ids: pd.Series, lines: pd.DataFrame, as_of) -> pd.Series | None:
    r = rules(ctx)
    if not r["enabled"]:
        return None
    return ids.astype(str).map(lco_service.stages(lines, as_of, r)).fillna("unknown")


def effects(df: pd.DataFrame, stage_of: pd.Series) -> list[dict]:
    d = df.assign(stage=df["account_pid"].map(stage_of))
    rows = []
    for s in stage.ORDER:
        g = d[d["stage"] == s]
        nt, nc = int((g["z_offer"] == 1).sum()), int((g["z_offer"] == 0).sum())
        if nt < MIN_ARM or nc < MIN_ARM:
            rows.append({"stage": s, "n_t": nt, "n_c": nc, "available": False})
            continue
        r = stratum_effect(g["y"] - g["k"].fillna(0.0), g["x"], g["z_offer"])
        rows.append({"stage": s, "n_t": nt, "n_c": nc, "available": True, "est": float(r["est"]),
                     "ci": [float(r["est"] - Z95 * r["se"]), float(r["est"] + Z95 * r["se"])]})
    return rows


def report(ctx: EngineContext, df: pd.DataFrame, a: dict) -> list[str]:
    if not rules(ctx)["enabled"]:
        return []
    out = ["", "## Tahap pelanggan (LCO)", ""]
    _, mp = ctx.assignment()
    if "lc_stage" in mp and len(df):
        rows = effects(df, mp.set_index("account_pid")["lc_stage"])
        ctx.state.setdefault("lco", {}).setdefault("effects", {})[a["experiment_id"]] = rows
        out += ["| Tahap | Perlakuan | Kontrol | Margin bersih vs kontrol per member | CI 95% |", "|---|---|---|---|---|"]
        out += [(f"| {x['stage']} | {x['n_t']:,} | {x['n_c']:,} | Rp{x['est']:,.0f} | Rp{x['ci'][0]:,.0f} s.d. "
                 f"Rp{x['ci'][1]:,.0f} |" if x["available"] else
                 f"| {x['stage']} | {x['n_t']:,} | {x['n_c']:,} | belum cukup | — |").replace(",", ".")
                for x in rows if x["n_t"] + x["n_c"] > 0]
    for k, name in MODELS:
        s = ppi_service.summary((a.get("ml") or {}).get(k), "lco")
        if s:
            out.append(f"- {name}: {s}.")
    return out if len(out) > 3 else []
