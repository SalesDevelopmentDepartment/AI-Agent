from __future__ import annotations

import pandas as pd

from hp.application import action_pack_service as packs
from hp.application.dataset_service import offer_skus
from hp.application.engine import model_registry
from hp.application.engine.context import MAPPING_FILE, EngineContext
from hp.application.guardrail_service import monitor, summary_lines

HOLDOUT_LOG = "global_holdout_log.csv"


def _assignment(ctx: EngineContext, run: str) -> pd.DataFrame:
    log = ctx.storage.read_frame(run, HOLDOUT_LOG)
    mp = ctx.storage.read_frame(run, MAPPING_FILE, dtype={"account_id": "string"})
    a = log.merge(mp, on="account_pid")
    held = a["holdout"].astype(str).str.lower().isin(["true", "1"])
    return pd.DataFrame({"account_id": a["account_id"].astype(str), "z_offer": (~held).astype(int)})


def stop(ctx: EngineContext, as_of, p: dict, reason: str, status: str, lines_md: list[str]) -> str:
    ctx.state["production"].remove(p)
    ctx.state.setdefault("production_ended", []).append(
        {k: p.get(k) for k in ("category", "experiment_id", "since", "rollout_runs", "holdout_results")}
        | {"ended": str(pd.Timestamp(as_of).date()), "reason": reason, "status": status})
    run = ctx.storage.new_run(as_of, f"production_stop_{p['category']}")
    ctx.storage.write(run, packs.status_files(f"Kebijakan produksi dihentikan: {p['category']}", lines_md + [
        f"- **App team**: hentikan rollout produksi kategori {p['category']} mulai hari ini.",
        "- Log holdout dan rollout tetap disimpan untuk audit."]))
    model_registry.record_stop(ctx, as_of, run, p["experiment_id"], status, reason)
    ctx.log(as_of, "PRODUCTION_STOP", category=p["category"], experiment_id=p["experiment_id"], reason=reason)
    return run


def monitor_production(ctx: EngineContext, ds, as_of) -> None:
    for p in list(ctx.state["production"]):
        runs, start = p.get("rollout_runs") or [], p.get("current_rollout")
        if not runs or not start or pd.Timestamp(as_of) <= pd.Timestamp(start):
            continue
        result = monitor(assignment=_assignment(ctx, runs[-1]), test_skus=offer_skus(ds, p["cfg"]), start=start,
                         as_of=as_of, thresholds=ctx.gov.get("guardrails", {}), inventory=ctx.inventory,
                         feedback=ctx.feedback)
        before = set(p.get("blocked_stores", []))
        new = sorted(set(result["blocked_stores"]) - before)
        released = sorted(before - set(result["blocked_stores"]))
        p["blocked_stores"] = sorted(result["blocked_stores"])
        p["guardrail"] = result
        if released:
            ctx.log(as_of, "PRODUCTION_STORE_RELEASE", category=p["category"], experiment_id=p["experiment_id"],
                    stores=released)
        systemic = bool((result.get("systemic_stockout") or {}).get("flag"))
        if systemic and not p.get("stockout_systemic"):
            ctx.log(as_of, "GUARDRAIL_STOCKOUT_SYSTEMIC", category=p["category"], experiment_id=p["experiment_id"],
                    median_increase=result["systemic_stockout"]["median"])
        p["stockout_systemic"] = systemic
        if new:
            run = ctx.storage.new_run(as_of, f"production_guardrail_{p['category']}")
            files = {"app_team__blocked_stores.csv": pd.DataFrame({"store_id": new})}
            files.update(packs.status_files(
                f"Guardrail produksi: toko diblokir dari rollout {p['category']}",
                summary_lines(result) + ["- Member di toko ini tidak menerima offer pada rollout berikutnya.",
                                         "- Mereka tetap dihitung dalam evaluasi global holdout (ITT)."]))
            ctx.storage.write(run, files)
            ctx.log(as_of, "PRODUCTION_STORE_BLOCK", category=p["category"], experiment_id=p["experiment_id"],
                    stores=new)
        if result["unmonitored"] and p.get("unmonitored") != result["unmonitored"]:
            ctx.log(as_of, "PRODUCTION_GUARDRAIL_UNMONITORED", category=p["category"],
                    experiment_id=p["experiment_id"], guardrails=result["unmonitored"])
        p["unmonitored"] = result["unmonitored"]
        if result["suspend"]:
            stop(ctx, as_of, p, "guardrail", "dihentikan (guardrail produksi)",
                 summary_lines(result) + ["- Penerima offer produksi dibandingkan dengan global holdout."])
