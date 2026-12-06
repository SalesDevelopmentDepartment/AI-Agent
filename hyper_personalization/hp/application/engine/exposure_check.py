from __future__ import annotations

import pandas as pd

from hp.application import action_pack_service as packs
from hp.application import exposure_service
from hp.application.engine.context import EngineContext
from hp.domain.timing_channel import schedule as tch

PAYLOAD_FILE = "app_team__offer_payload_RESTRICTED.csv"


def _recipients(ctx: EngineContext) -> pd.DataFrame:
    a = ctx.active
    runs = [a["plan_dir"]] + ([a["cohort2_dir"]] if a.get("cohort2_dir") else [])
    runs += [s["run"] for s in a.get("ladder", []) if s.get("sent") and s.get("run")]
    pay = pd.concat([ctx.storage.read_frame(r, PAYLOAD_FILE, dtype={"account_id": "string"}) for r in runs],
                    ignore_index=True)
    return pay[[c for c in ("account_id", "voucher_id", "cohort", "timing_arm", "channel") if c in pay]]


def monitor_exposure(ctx: EngineContext, as_of) -> dict:
    a = ctx.active
    asg, mp = ctx.assignment()
    ids = asg.merge(mp, on="account_pid")
    control = ids.loc[ids["z_offer"] == 0, "account_id"].astype(str)
    r = exposure_service.measure(recipients=_recipients(ctx), control_ids=control, experiment_id=a["experiment_id"],
                                 start=a["t0_c1"], as_of=as_of, thresholds=ctx.gov.get("exposure", {}),
                                 redemption=ctx.redemption, delivery=ctx.delivery, events=ctx.exposure_events)
    rec = _recipients(ctx)
    if "timing_arm" in rec and ctx.redemption is not None:
        red = ctx.redemption.redemptions(a["experiment_id"], a["t0_c1"], as_of)
        if red is not None:
            a["timing_channel"] = tch.arm_effect(rec, red["account_id"].astype(str))
    previous = a.get("exposure") or {}
    new_failed = sorted(set(r["failed_vouchers"]) - set(previous.get("failed_vouchers", [])))
    new_contamination = len(r["contamination"]) > previous.get("contamination", 0)
    if (r["delivery_failure"]["flagged"] and new_failed) or new_contamination:
        run = ctx.storage.new_run(as_of, "exposure")
        files = packs.status_files(f"Exposure dan funnel: {a['experiment_id']}", exposure_service.summary_lines(r) + [
            "- **App team**: sinkronkan ulang voucher di `app_team__delivery_failures_RESTRICTED.csv`."
            if new_failed and r["delivery_failure"]["flagged"] else "",
            "- **POS / IT**: periksa pengikatan voucher ke account; member pembanding tidak boleh dapat menukar."
            if new_contamination else ""])
        if new_failed and r["delivery_failure"]["flagged"]:
            pay = _recipients(ctx)
            files["app_team__delivery_failures_RESTRICTED.csv"] = pay[pay["voucher_id"].astype(str).isin(new_failed)]
            ctx.log(as_of, "DELIVERY_ALERT", experiment_id=a["experiment_id"],
                    failure_rate=r["delivery_failure"]["rate"], new_failed=len(new_failed))
        if new_contamination:
            ctx.log(as_of, "CONTAMINATION", experiment_id=a["experiment_id"], accounts=len(r["contamination"]))
        ctx.storage.write(run, files)
    if r["unmonitored"] and previous.get("unmonitored") != r["unmonitored"]:
        ctx.log(as_of, "EXPOSURE_UNMONITORED", experiment_id=a["experiment_id"], steps=r["unmonitored"])
    total = r["funnel"].iloc[0].to_dict()
    a["exposure"] = {"as_of": r["as_of"], "funnel": {k: (None if pd.isna(v) else v) for k, v in total.items()},
                     "unmonitored": r["unmonitored"], "failed_vouchers": r["failed_vouchers"],
                     "delivery_failure": r["delivery_failure"], "contamination": len(r["contamination"]),
                     "summary": exposure_service.summary_lines(r)}
    return a["exposure"]
