from __future__ import annotations

from pathlib import Path

import pandas as pd

from hp.application import action_pack_service as packs
from hp.application.dataset_service import build_outcomes
from hp.application.engine import (bia_tuning, bnd_ml, contact_policy, fairness_check, ladder, launch,
                                   model_registry, loy_ml, new_product_eval, ppi_choice, prm_ml, sow_choice, sup_ml,
                                   supplier_eval, wbk_ml, winback_eval)
from hp.application.engine import lco_status, mom_status
from hp.application.engine.ppi_status import report as ppi_report
from hp.application.engine.context import OUTCOME_COLUMNS, OUTCOME_FILE, EngineContext
from hp.application.engine.outcome_policy import apply_outcome
from hp.application.guardrail_service import summary_lines
from hp.application.reports.evaluation_report import render_report
from hp.domain.engine.freshness import covers
from hp.domain.experiment.decision import DECISIONS, decide
from hp.domain.experiment import materiality
from hp.domain.experiment.estimation import estimate
from hp.domain.offer import arms


def outcomes(ctx: EngineContext, lines, cohorts: list[int], outcome_transform) -> pd.DataFrame:
    a = ctx.active
    asg, _ = ctx.assignment()
    parts = []
    for c in cohorts:
        t0 = a["t0_c1"] if c == 1 else a["t0_c2"]
        parts.append(build_outcomes(lines, asg[asg["cohort"] == c], a["cfg"], t0, a["post_days"], ctx.secret))
    df = pd.concat(parts, ignore_index=True)
    return outcome_transform(df) if outcome_transform else df


def _arm_of(ctx: EngineContext, a: dict, stage: int) -> pd.Series:
    if not a["cfg"].get("arms"):
        return pd.Series(dtype=object)
    _, mp = ctx.assignment()
    pid = mp.set_index(mp["account_id"].astype(str))["account_pid"]
    parts = []
    for run in (a.get("plan_dir"), a.get("cohort2_dir") if stage == 2 else None):
        p = Path(run) / contact_policy.PAYLOAD if run else None
        if p is not None and p.is_file():
            pay = pd.read_csv(p, dtype={"account_id": "string"})
            if "arm" in pay:
                parts.append(pd.Series(pay["arm"].to_numpy(), index=pay["account_id"].astype(str).map(pid).to_numpy()))
    return pd.concat(parts) if parts else pd.Series(dtype=object)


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
    ctx.storage.write(run, {OUTCOME_FILE: df[[c for c in OUTCOME_COLUMNS if c in df.columns]]})
    a["outcomes_run"] = run
    report = render_report(res, dec, f"Evaluasi {a['experiment_id']} tahap {stage}")
    if a.get("exposure"):
        report += "\n## Exposure dan funnel\n\n" + "\n".join(a["exposure"]["summary"]) + "\n"
    arm_md = arms.lines_md(arms.compare(df, _arm_of(ctx, a, stage)))
    if arm_md:
        report += "\n## Perbandingan lengan perlakuan\n\n" + "\n".join(arm_md) + "\n"
    report += "\n## Nilai Buy It Again (holdout)\n\n" + "\n".join(bia_tuning.holdout_report(ctx, lines, a, stage)) + "\n"
    report += "\n## Dampak per kelompok (fairness)\n\n" + "\n".join(
        fairness_check.benefit(ctx, ds, lines, as_of, run, df, stage)) + "\n"
    report += "\n".join(ladder.summary_md(a) + winback_eval.report(ctx, lines, df, a)
                        + new_product_eval.report(ctx, lines, df, a) + prm_ml.report(ctx, df, a, lines, stage)
                        + wbk_ml.report(ctx, df, a, lines, stage) + loy_ml.report(ctx, df, a, lines, stage)
                        + bnd_ml.report(ctx, df, a, lines, stage) + sup_ml.report(ctx, ds, df, a, lines, stage)
                        + supplier_eval.report(ctx, lines, df, a) + ppi_choice.report(ctx, df, a, stage)
                        + sow_choice.report(ctx, df, a, stage) + ppi_report(ctx, a)
                        + lco_status.report(ctx, df, a) + mom_status.report(ctx, a)) + "\n"
    if (a.get("ml") or {}).get("early_check"):
        ctx.log(as_of, "ML_EARLY_CHECK", experiment_id=a["experiment_id"],
                **{k: v for k, v in a["ml"]["early_check"].items() if isinstance(v, (int, float, str, bool))})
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
    proj, limit = _projection(ctx, a, res["primary"])
    if proj is not None:
        a["projection"] = proj
        report += "\n## Proyeksi uang bila diteruskan\n\n" + "\n".join(materiality.lines_md(proj, limit)) + "\n"
        code = materiality.apply(dec["code"], proj, limit)
        if code != dec["code"]:
            dec = {**dec, "code": code, "penjelasan": DECISIONS[code]}
        ctx.log(as_of, "PROJECTION", experiment_id=a["experiment_id"], **{k: round(v, 2) for k, v in proj.items()},
                min_annual_net_rp=limit)
    return finalize(ctx, as_of, dec, report, run)


def _projection(ctx: EngineContext, a: dict, primary: dict) -> tuple[dict | None, float | None]:
    n = a.get("n_target_s1")
    if not n:
        return None, None
    limit = (ctx.gov.get("materiality") or {}).get("min_annual_net_rp")
    proj = materiality.project(primary, n, a["cfg"]["windows"]["treatment_days"], ctx.gov.get("global_holdout_share"))
    return proj, (float(limit) if limit is not None else None)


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
