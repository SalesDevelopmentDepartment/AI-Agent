from __future__ import annotations

import copy

import pandas as pd

from hp.application import action_pack_service as packs
from hp.application import holdout_service
from hp.application.dataset_service import build_targeting
from hp.application.engine import fairness_check, model_registry
from hp.application.engine.context import EngineContext
from hp.domain.experiment.holdout import global_holdout_mask
from hp.domain.experiment.randomization import pseudonymize
from hp.domain.offer.payloads import offer_payload


def rollouts(ctx: EngineContext, ds, lines, as_of) -> None:
    share = ctx.gov["global_holdout_share"]
    for p in ctx.state["production"]:
        if as_of < pd.Timestamp(p["next_rollout"]):
            continue
        cfg = copy.deepcopy(p["cfg"])
        cfg["eligibility"]["global_holdout_share"] = None
        scored, meta = build_targeting(ds, lines, cfg, as_of, ctx.secret)
        e = scored[scored["eligible"] & (scored["s_flag"] == 1)].copy()
        ids = e["account_id"].astype(str).to_numpy()
        e["holdout"] = global_holdout_mask(ids, ctx.secret, share)
        e["account_pid"] = pseudonymize(ids, ctx.secret)
        run = ctx.storage.new_run(as_of, f"production_{p['category']}")
        pay = offer_payload(e[~e["holdout"]], cfg["offer"], p["experiment_id"] + "-PROD", as_of,
                            cfg["windows"]["treatment_days"], "prod")
        files = {"app_team__offer_payload_RESTRICTED.csv": pay,
                 "global_holdout_log.csv": e[["account_pid", "holdout", "score"]]}
        files.update(packs.status_files(
            f"Rollout produksi: {p['category']}",
            [f"- Policy {meta['policy_version']}, penerima {len(pay):,}, holdout {int(e['holdout'].sum()):,}.",
             "- Holdout tidak menerima offer personal; dipakai untuk evaluasi jangka panjang."]))
        ctx.storage.write(run, files)
        eligible = scored.loc[scored["eligible"], "account_id"].astype(str)
        eligible = eligible[~global_holdout_mask(eligible, ctx.secret, share)]
        p["fairness"] = fairness_check.check(ctx, ds, lines, as_of, run, eligible, pay["account_id"],
                                             cfg["offer"]["discount_pct"], p.get("face_value_max") or 0.0,
                                             p["experiment_id"] + "-PROD")
        p["drift"] = model_registry.check_drift(ctx, lines, as_of, run, p, scored)
        p.setdefault("rollout_runs", []).append(run)
        p["next_rollout"] = str((as_of + pd.Timedelta(days=cfg["windows"]["treatment_days"])).date())
        ctx.log(as_of, "PRODUCTION_ROLLOUT", category=p["category"], recipients=int(len(pay)))


def holdout_evaluations(ctx: EngineContext, lines, as_of, fresh: dict | None = None) -> None:
    every = int(ctx.gov.get("holdout_eval_every_days") or holdout_service.EVAL_EVERY_DAYS)
    if fresh is not None:
        if fresh["through"] is None:
            return
        as_of = min(pd.Timestamp(as_of), pd.Timestamp(fresh["through"]) + pd.Timedelta(days=1))
    for p in list(ctx.state["production"]):
        if not p.get("rollout_runs") or not holdout_service.due(p, as_of, every):
            continue
        pop = pd.concat([ctx.storage.read_frame(r, "global_holdout_log.csv") for r in p["rollout_runs"]],
                        ignore_index=True)
        res = holdout_service.evaluate(lines, pop[["account_pid", "holdout"]], p["category"], p["since"], as_of,
                                       ctx.secret)
        actions = ["- Evaluasi berikutnya dijadwalkan otomatis oleh mesin."]
        if res["verdict"] == "NEGATIVE":
            ctx.state["production"].remove(p)
            actions = [f"- **App team**: hentikan rollout produksi kategori {p['category']} mulai hari ini.",
                       "- Kebijakan dihentikan karena dampak kumulatifnya terhadap kontribusi bersih negatif."]
        run = ctx.storage.new_run(as_of, f"holdout_{p['category']}")
        files = {"holdout_evaluation.json": res}
        files.update(packs.status_files(f"Evaluasi global holdout: {p['category']}",
                                        holdout_service.summary_lines(res) + actions))
        ctx.storage.write(run, files)
        p["holdout_last_eval"] = str(pd.Timestamp(as_of).date())
        p.setdefault("holdout_results", []).append(
            {"as_of": res["as_of"], "verdict": res["verdict"], "est": res["total"]["est"],
             "ci": res["total"]["ci"], "waiting_for_discount": res["waiting_for_discount"]})
        ctx.log(as_of, "HOLDOUT_EVAL", category=p["category"], verdict=res["verdict"],
                est=res["total"]["est"], ci=res["total"]["ci"], waiting_for_discount=res["waiting_for_discount"])
        if res["verdict"] == "NEGATIVE":
            ctx.log(as_of, "PRODUCTION_STOP", category=p["category"], reason="holdout_negative")
