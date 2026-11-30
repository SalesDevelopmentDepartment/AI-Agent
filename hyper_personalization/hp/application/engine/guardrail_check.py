from __future__ import annotations

import pandas as pd

from hp.application import action_pack_service as packs
from hp.application.dataset_service import offer_skus
from hp.application.engine.context import EngineContext
from hp.application.guardrail_service import monitor, summary_lines


def monitor_active(ctx: EngineContext, ds, as_of) -> dict:
    a = ctx.active
    asg, mp = ctx.assignment()
    result = monitor(assignment=asg.merge(mp, on="account_pid")[["account_id", "z_offer"]],
                     test_skus=offer_skus(ds, a["cfg"]), start=a["t0_c1"], as_of=as_of,
                     thresholds=ctx.gov.get("guardrails", {}), inventory=ctx.inventory, feedback=ctx.feedback)
    before = set(a.get("blocked_stores", []))
    new = sorted(set(result["blocked_stores"]) - before)
    released = sorted(before - set(result["blocked_stores"]))
    a["blocked_stores"] = sorted(result["blocked_stores"])
    a["guardrail"] = result
    if released:
        ctx.log(as_of, "GUARDRAIL_STORE_RELEASE", experiment_id=a["experiment_id"], stores=released)
    systemic = bool((result.get("systemic_stockout") or {}).get("flag"))
    if systemic and not a.get("stockout_systemic"):
        ctx.log(as_of, "GUARDRAIL_STOCKOUT_SYSTEMIC", experiment_id=a["experiment_id"],
                median_increase=result["systemic_stockout"]["median"])
    a["stockout_systemic"] = systemic
    if new:
        run = ctx.storage.new_run(as_of, "guardrail")
        files = {"app_team__blocked_stores.csv": pd.DataFrame({"store_id": new})}
        files.update(packs.status_files(
            "Guardrail: toko diblokir dari offer baru",
            summary_lines(result) + ["- Account di toko ini tetap dihitung dalam analisis ITT.",
                                     "- App team tidak mengirim offer baru ke member dengan toko utama di atas."]))
        ctx.storage.write(run, files)
        ctx.log(as_of, "GUARDRAIL_STORE_BLOCK", experiment_id=a["experiment_id"], stores=new)
    if result["unmonitored"] and a.get("unmonitored") != result["unmonitored"]:
        ctx.log(as_of, "GUARDRAIL_UNMONITORED", experiment_id=a["experiment_id"], guardrails=result["unmonitored"])
    a["unmonitored"] = result["unmonitored"]
    return result
