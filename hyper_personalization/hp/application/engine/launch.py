from __future__ import annotations

import numpy as np
import pandas as pd

from hp.application import action_pack_service as packs
from hp.application.planners import planner_for
from hp.application.dataset_service import build_targeting
from hp.application.engine import (bia_tuning, contact_policy, fairness_check, ladder, model_registry, payload_hints,
                                   bnd_ml, loy_ml, lco_status, mom_status, nbo_gate, ppi_choice, ppi_status, prm_ml,
                                   production, sow_choice,
                                   sup_ml, wbk_ml)
from hp.application.engine.context import ASSIGNMENT_FILE, MAPPING_FILE, EngineContext
from hp.domain.contact import nba
from hp.domain.offer import arms
from hp.domain.experiment.randomization import assign, hmac_uniform
from hp.domain.planning.rules import data_gates, next_non_ramadan_start
from hp.domain.shared.calendar import overlaps_ramadan
from hp.domain.shared.identifiers import slug
from hp.domain.timing_channel import schedule as tch


def _identity_share(lines: pd.DataFrame, prep_info: dict) -> float:
    ident = prep_info.get("identity_share_sales")
    if ident is not None:
        return ident
    pos = lines["net_sales"] > 0
    return float(lines.loc[lines["identified"] & pos, "net_sales"].sum() / lines.loc[pos, "net_sales"].sum())


def plan_and_launch(ctx: EngineContext, ds, lines, prep_info, as_of) -> dict:
    fails = data_gates(prep_info, _identity_share(lines, prep_info), ctx.gov)
    slot = contact_policy.allocate_slot(ctx)
    nbo_gate.check(ctx, lines, as_of)
    ds = prm_ml.attach(ctx, contact_policy.apply(ctx, ds, as_of, slot), lines, as_of)
    ds = loy_ml.attach(ctx, wbk_ml.attach(ctx, ds, lines, as_of), lines, as_of)
    ds = sup_ml.attach(ctx, bnd_ml.attach(ctx, ds, lines, as_of), lines, as_of)
    ds = ppi_choice.attach(ctx, ds, lines, as_of)
    ds = sow_choice.attach(ctx, ds, lines, as_of)
    ppi_status.record(ctx, ds, lines, as_of)
    lco_status.record(ctx, lines, as_of)
    mom_status.record(ctx, lines, as_of)
    ex = prm_ml.excluded(ctx, ds.get("prm_ml"))
    ex = loy_ml.excluded(ctx, ds.get("loy_ml"), wbk_ml.excluded(ctx, ds.get("wbk_ml"), ex))
    ex = sup_ml.excluded(ctx, ds.get("sup_ml"), bnd_ml.excluded(ctx, ds.get("bnd_ml"), ex))
    plan = planner_for(ctx.base_cfg).plan_cycle(ds, lines, ctx.base_cfg, ctx.gov, as_of, ctx.secret, ex, fails)
    run = ctx.storage.new_run(as_of, "plan")
    cand = plan["candidates"]
    if isinstance(cand, pd.DataFrame) and len(cand):
        ctx.storage.write(run, {"data_science__category_candidates.csv": cand})
    if plan["status"] != "GO":
        nxt = plan.get("next_start") or str((as_of + pd.Timedelta(days=28)).date())
        ctx.state["next_check"] = nxt
        ctx.storage.write(run, packs.status_files(
            f"Keputusan mesin: {plan['status']}",
            [f"- {r}" for r in plan["reasons"]]
            + [f"- Mesin memeriksa ulang pada {nxt}.",
               "- Lihat `data_science__category_candidates.csv` untuk alasan per kategori."]))
        ctx.log(as_of, plan["status"], reasons=plan["reasons"], next_check=nxt)
        return {"action": plan["status"], "reasons": plan["reasons"], "next_check": nxt, "dir": run}

    ctx.state["cycle"] += 1
    cfg = plan["cfg"]
    exp_id = f"{cfg['experiment_id']}-C{ctx.state['cycle']:02d}-{slug(plan['category'], upper=True)}"
    cfg["experiment_id"] = exp_id
    scored, meta = build_targeting(ds, lines, cfg, as_of, ctx.secret)
    e = scored[scored["eligible"]].reset_index(drop=True)
    unit = cfg.get("randomization_unit", "account_id")
    asg = assign(e, cfg["design"]["selected"], exp_id, ctx.secret, meta["policy_version"],
                 str(as_of.date()), unit_col=unit)
    u = hmac_uniform(e[unit].astype(str).to_numpy(), ctx.secret, f"{exp_id}|cohort")
    asg["cohort"] = np.where(u < 0.5, 1, 2)
    mapping = pd.DataFrame({"account_id": e["account_id"], "account_pid": asg["account_pid"]})
    for c in ("sku", "sku_category", "segment", "source", "sku_choice", "category_choice", "anchor_sku"):
        if c in e:
            mapping[c] = e[c].astype(str).to_numpy()
    lc = lco_status.stage_column(ctx, e["account_id"], lines, as_of)
    if lc is not None:
        mapping["lc_stage"] = lc.to_numpy()
    for m in (prm_ml, wbk_ml, loy_ml, bnd_ml, sup_ml):
        mapping = m.on_launch(ctx, ds, mapping, plan, exp_id)
    if "allowance_rp" in e:
        mapping["allowance_rp"] = e["allowance_rp"].astype(float).round().to_numpy()
    if "sku" in e and cfg["offer"].get("unit") == "sku":
        cfg["offer"]["skus"] = sorted(e["sku"].astype(str).unique())
    ctx.storage.write(run, {ASSIGNMENT_FILE: asg, MAPPING_FILE: mapping})
    if ds.get("nba"):
        r = ds["nba"]
        ctx.storage.write(run, {"nba_allocation.json": {
            "program": ctx.program, "programs": r["programs"], "period_days": r["period_days"],
            "period": nba.period(as_of, r["period_days"]), "shares": nba.shares(r["weights"], r["programs"]),
            "propensity": nba.shares(r["weights"], r["programs"]).get(ctx.program),
            "weights": r["weights"], "segment_weights": r.get("segment_weights") or {},
            "segmentation": r.get("segmentation") or "rfm", "mode": r.get("mode"), "queue_fraction": cfg["eligibility"].get("queue_fraction")}})
    post = meta["derived_post_days"]
    c1_end = as_of + pd.Timedelta(days=cfg["windows"]["treatment_days"] + post)
    ctx.state["active"] = {"experiment_id": exp_id, "category": plan["category"], "cfg": cfg,
                           "plan_dir": run, "post_days": post, "t0_c1": str(as_of.date()),
                           "c1_end": str(c1_end.date()), "t0_c2": None, "c2_end": None,
                           "policy_version": meta["policy_version"], "face_value_max": plan["face_value_max"],
                           "design_row": plan["design_row"], "rationale": plan["rationale"], "slot": slot,
                           "n_target_s1": int(meta["n_selected_s1"]), "ml": (prm_ml.summary(ds.get("prm_ml")) or wbk_ml.summary(ds.get("wbk_ml"))
                                  or loy_ml.summary(ds.get("loy_ml")) or bnd_ml.summary(ds.get("bnd_ml"), cfg)
                                  or sup_ml.summary(ds.get("sup_ml"), cfg))}
    ctx.state["status"] = "RUNNING_STAGE1"
    ctx.state["next_check"] = None
    model_registry.register_launch(ctx, ds, lines, prep_info, as_of, run, scored, plan, cfg, meta["policy_version"])
    prm_ml.record_launch(ctx, exp_id, ds.get("prm_ml"))
    wbk_ml.record_launch(ctx, exp_id, ds.get("wbk_ml"))
    loy_ml.record_launch(ctx, exp_id, ds.get("loy_ml"))
    bnd_ml.record_launch(ctx, exp_id, ds.get("bnd_ml"))
    sup_ml.record_launch(ctx, exp_id, ds.get("sup_ml"))
    launch_cohort(ctx, ds, lines, 1, as_of, c1_end, run)
    recipients = asg.loc[asg["z_offer"] == 1, ["account_pid"]].merge(mapping, on="account_pid")["account_id"]
    ctx.active["fairness"] = fairness_check.check(
        ctx, ds, lines, as_of, run, e["account_id"], recipients, cfg["offer"]["discount_pct"],
        plan["face_value_max"], exp_id)
    ctx.log(as_of, "LAUNCH", experiment_id=exp_id, category=plan["category"],
            discount_pct=cfg["offer"]["discount_pct"], design=plan["design_row"]["design"],
            n_accounts=int(len(asg)), evaluate_on=str(c1_end.date()))
    return {"action": "LAUNCH", "experiment_id": exp_id, "rationale": plan["rationale"], "dir": run}


def launch_cohort(ctx: EngineContext, ds, lines, cohort: int, t0, eval_date, run: str) -> None:
    a = ctx.active
    asg, mp = ctx.assignment()
    cg = asg[asg["cohort"] == cohort].merge(mp, on="account_pid")
    rec = cg[cg["z_offer"] == 1]
    blocked = set(a.get("blocked_stores", []))
    if blocked:
        home = ds["accounts"].set_index(ds["accounts"]["account_id"].astype(str))["home_store_id"].astype(str)
        rec = rec[~rec["account_id"].astype(str).map(home).isin(blocked)]
    bia = bia_tuning.current(ctx, lines, t0)
    files = packs.launch_files(
        exp_id=a["experiment_id"], cohort=cohort, cfg=a["cfg"], recipients=rec, experiment_accounts=cg,
        accounts=ds["accounts"], lines=lines, t0=t0, eval_date=eval_date, face_value_max=a["face_value_max"],
        rationale=a["rationale"], design_row=a["design_row"], bia_half_life=bia["half_life_days"])
    files = bia_tuning.split_holdout(ctx, files)
    stepped = ladder.message_step(ctx, files, cohort, t0)
    if a["cfg"].get("arms") and not stepped:
        files[contact_policy.PAYLOAD] = arms.split(files[contact_policy.PAYLOAD], a["cfg"]["arms"], ctx.secret,
                                                   a["experiment_id"])
        n = files[contact_policy.PAYLOAD]["arm"].value_counts().to_dict()
        files[packs.SUMMARY] += ("- **Lengan perlakuan**: " + ", ".join(f"{arms.LABELS.get(k, k)} {v:,}" for k, v in n.items())
                                 + " (diacak di antara penerima, kolom `arm` di payload).\n")
    hr = payload_hints.rules(ctx.gov)
    if hr["enabled"]:
        try:
            files[contact_policy.PAYLOAD] = payload_hints.apply(files[contact_policy.PAYLOAD], a["cfg"], ds, lines, t0, hr)
            files[packs.SUMMARY] += payload_hints.summary_line(files[contact_policy.PAYLOAD])
        except Exception as e:
            ctx.log(t0, "PAYLOAD_HINTS_FAILED", experiment_id=a["experiment_id"], error=f"{type(e).__name__}: {e}")
    r = tch.rules(ctx.gov)
    if r["enabled"]:
        pay = tch.schedule(files[contact_policy.PAYLOAD], ds["accounts"], lines, t0, a["experiment_id"], ctx.secret, r)
        win = int(((r.get("channels") or {}).get(tch.PUSH) or {}).get("window_days") or 28)
        pay = tch.apply_caps(pay, contact_policy.channel_history(ctx, t0, win), r)
        files[contact_policy.PAYLOAD] = pay
        files["finance__channel_cost.json"] = tch.channel_cost(pay, r)
        files[packs.SUMMARY] += tch.summary_line(pay)
    ctx.storage.write(run, files)
    contact_policy.record_offer(ctx, run, files[contact_policy.PAYLOAD], f"{a['experiment_id']} cohort {cohort}")
    production.add_spend(ctx, "experiment", len(files[contact_policy.PAYLOAD]), 0.0 if stepped else a["face_value_max"])


def maybe_launch_cohort2(ctx: EngineContext, ds, lines, as_of) -> dict:
    a = ctx.active
    days = a["cfg"]["windows"]["treatment_days"] + a["post_days"]
    if ctx.gov.get("exclude_ramadan_windows", True) and overlaps_ramadan(as_of, as_of + pd.Timedelta(days=days)):
        nxt = next_non_ramadan_start(as_of, days)
        ctx.state["status"] = "WAIT_COHORT2"
        if as_of < nxt:
            return {"action": "WAIT_COHORT2", "until": str(nxt.date())}
    end = as_of + pd.Timedelta(days=days)
    run = ctx.storage.new_run(as_of, "launch_cohort2")
    a.update({"t0_c2": str(as_of.date()), "c2_end": str(end.date()), "cohort2_dir": run})
    launch_cohort(ctx, ds, lines, 2, as_of, end, run)
    ctx.state["status"] = "RUNNING_STAGE2"
    ctx.log(as_of, "LAUNCH_COHORT2", experiment_id=a["experiment_id"], evaluate_on=str(end.date()))
    return {"action": "LAUNCH_COHORT2", "evaluate_on": str(end.date()), "dir": run}
