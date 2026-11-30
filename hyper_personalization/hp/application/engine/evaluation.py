from __future__ import annotations

import pandas as pd

from hp.application import action_pack_service as packs
from hp.application.dataset_service import build_outcomes
from hp.application.engine import fairness_check, launch, model_registry
from hp.application.engine.context import EngineContext
from hp.application.engine.outcome_policy import apply_outcome
from hp.application.guardrail_service import summary_lines
from hp.application.reports.evaluation_report import render_report
from hp.domain.engine.freshness import covers
from hp.domain.experiment.decision import DECISIONS, decide
from hp.domain.experiment.estimation import estimate


def outcomes(ctx: EngineContext, lines, cohorts: list[int], outcome_transform) -> pd.DataFrame:
    a = ctx.active
    asg, _ = ctx.assignment()
    parts = []
    for c in cohorts:
        t0 = a["t0_c1"] if c == 1 else a["t0_c2"]
        parts.append(build_outcomes(lines, asg[asg["cohort"] == c], a["cfg"], t0, a["post_days"], ctx.secret))
    df = pd.concat(parts, ignore_index=True)
    return outcome_transform(df) if outcome_transform else df


def maybe_evaluate(ctx: EngineContext, ds, lines, as_of, outcome_transform, fresh: dict | None = None) -> dict:
    a = ctx.active
    stage = 1 if ctx.state["status"] == "RUNNING_STAGE1" else 2
    due = pd.Timestamp(a["c1_end"] if stage == 1 else a["c2_end"])
    if as_of < due:
        return {"action": "WAIT", "experiment_id": a["experiment_id"], "stage": stage, "evaluate_on": str(due.date())}
    if fresh is not None and not covers(fresh, due - pd.Timedelta(days=1)):
        return {"action": "WAIT_DATA", "experiment_id": a["experiment_id"], "stage": stage,
                "evaluate_on": str(due.date()), "through": fresh["through"]}
    an = a["cfg"]["analysis"]
    df = outcomes(ctx, lines, [1] if stage == 1 else [1, 2], outcome_transform)
    res = estimate(df, an["alpha"], an["n_stages"], stage, an.get("winsor_cap"), an.get("n_bootstrap", 0))
    dec = decide(res["primary"], an["hurdle_per_account"], an["target_ci_halfwidth"],
                 a.get("guardrail", {}).get("suspend", []), stage, an["n_stages"], an.get("min_effect_of_interest"))
    a["last_estimate"] = {"est": res["primary"]["est"], "ci": list(res["primary"]["ci"])}
    run = ctx.storage.new_run(as_of, f"eval_stage{stage}")
    report = render_report(res, dec, f"Evaluasi {a['experiment_id']} tahap {stage}")
    if a.get("exposure"):
        report += "\n## Exposure dan funnel\n\n" + "\n".join(a["exposure"]["summary"]) + "\n"
    report += "\n## Dampak per kelompok (fairness)\n\n" + "\n".join(
        fairness_check.benefit(ctx, ds, lines, as_of, run, df, stage)) + "\n"
    ctx.log(as_of, f"EVALUATE_STAGE{stage}", experiment_id=a["experiment_id"], decision=dec["code"],
            theta_H_net=res["primary"]["est"], ci=list(res["primary"]["ci"]))
    if dec["code"] == "CONTINUE_TO_NEXT_STAGE":
        ctx.storage.write(run, packs.decision_files(
            exp_id=a["experiment_id"], code=dec["code"], explanation=dec["penjelasan"], report_md=report,
            next_actions=["Mesin meluncurkan cohort 2 dengan policy dan assignment yang sama."]))
        ctx.state["status"] = "WAIT_COHORT2"
        return {"action": "CONTINUE", **launch.maybe_launch_cohort2(ctx, ds, lines, as_of)}
    if dec["code"] == "STOP_EARLY_EFFICACY":
        dec = decide(res["primary"], an["hurdle_per_account"], an["target_ci_halfwidth"], [], 2, 2,
                     an.get("min_effect_of_interest"))
    elif dec["code"] == "STOP_EARLY_HARM":
        dec = {**dec, "code": "STOP_NEGATIVE", "penjelasan": DECISIONS["STOP_NEGATIVE"]}
    return finalize(ctx, as_of, dec, report, run)


def suspend(ctx: EngineContext, as_of, guard: dict) -> dict:
    dec = {"code": "SUSPEND_GUARDRAIL",
           "penjelasan": DECISIONS["SUSPEND_GUARDRAIL"] + " Pelanggaran: " + "; ".join(guard["suspend"]) + ".",
           "guardrail_breaches": guard["suspend"]}
    report = "\n".join(["# Pemantauan guardrail", ""] + summary_lines(guard)) + "\n"
    return finalize(ctx, as_of, dec, report, ctx.storage.new_run(as_of, "guardrail_suspend"))


def finalize(ctx: EngineContext, as_of, dec, report, run) -> dict:
    a = ctx.active
    code = dec["code"]
    nxt = apply_outcome(ctx, code, a, as_of)
    model_registry.record_decision(ctx, as_of, run, a, code)
    nxt.append("Mesin merencanakan siklus berikutnya pada pemanggilan berikutnya.")
    ctx.storage.write(run, packs.decision_files(
        exp_id=a["experiment_id"], code=code, explanation=dec["penjelasan"], report_md=report,
        next_actions=nxt, warning=dec.get("peringatan_presisi")))
    ctx.log(as_of, "DECISION", experiment_id=a["experiment_id"], decision=code)
    ctx.state["status"], ctx.state["active"] = "IDLE", None
    return {"action": "DECISION", "decision": code, "dir": run}
