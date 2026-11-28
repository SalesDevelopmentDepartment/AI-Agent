from __future__ import annotations

from hp.application import action_pack_service as packs
from hp.application.engine.context import EngineContext
from hp.domain.engine.freshness import assess


def check(ctx: EngineContext, lines, as_of) -> dict:
    fresh = assess(lines, as_of, ctx.gov.get("data_freshness", {}))
    was_stale = bool((ctx.state.get("data") or {}).get("stale"))
    if fresh["stale"] and not was_stale:
        run = ctx.storage.new_run(as_of, "data_stale")
        ctx.storage.write(run, packs.status_files("Data transaksi terlambat", [
            f"- Data lengkap terakhir: {fresh['through'] or 'tidak ada'}; keterlambatan {fresh['lag_days']} hari, "
            f"batas {fresh['max_lag_days']} hari.",
            "- Mesin tidak meluncurkan, mengevaluasi, atau me-rollout kebijakan sampai data lengkap kembali.",
            "- Guardrail dan funnel tetap dipantau dari sumbernya masing-masing.",
            "- **DBA**: periksa ekstrak harian fact_sales; mesin melanjutkan otomatis saat data masuk."]))
        ctx.log(as_of, "DATA_STALE", through=fresh["through"], lag_days=fresh["lag_days"])
    elif was_stale and not fresh["stale"]:
        ctx.log(as_of, "DATA_RECOVERED", through=fresh["through"], lag_days=fresh["lag_days"])
    ctx.state["data"] = fresh
    return fresh


def hold(fresh: dict, **kw) -> dict:
    return {"action": "HOLD_STALE_DATA", "through": fresh["through"], "lag_days": fresh["lag_days"], **kw}
