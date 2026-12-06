from __future__ import annotations

import copy

import pandas as pd

from hp.application import action_pack_service as packs
from hp.application import economics_service, holdout_service
from hp.application.dataset_service import build_targeting
from hp.application.engine import contact_policy, fairness_check, model_registry
from hp.application.engine.context import MAPPING_FILE, EngineContext
from hp.application.engine.production_guardrail import HOLDOUT_LOG, stop
from hp.domain.experiment.holdout import global_holdout_mask
from hp.domain.experiment.randomization import pseudonymize
from hp.domain.offer import arms
from hp.domain.offer.payloads import offer_payload
from hp.domain.winback import policy as winback
from hp.domain.winback import segments as wb_segments

LADDER_FILE = "ladder_candidates_RESTRICTED.csv"


def rollouts(ctx: EngineContext, ds, lines, as_of) -> None:
    share = ctx.gov["global_holdout_share"]
    for p in ctx.state["production"]:
        if as_of < pd.Timestamp(p["next_rollout"]):
            continue
        cfg = copy.deepcopy(p["cfg"])
        cfg["eligibility"]["global_holdout_share"] = None
        allowed = contact_policy.apply(ctx, ds, as_of, own=p["experiment_id"] + "-PROD")
        scored, meta = build_targeting(allowed, lines, cfg, as_of, ctx.secret)
        e = scored[scored["eligible"] & (scored["s_flag"] == 1)].copy()
        ids = e["account_id"].astype(str).to_numpy()
        e["holdout"] = global_holdout_mask(ids, ctx.secret, share)
        e["account_pid"] = pseudonymize(ids, ctx.secret)
        run = ctx.storage.new_run(as_of, f"production_{p['category']}")
        offered = e[~e["holdout"]]
        if p.get("excluded_segments") and "segment" in offered:
            offered = offered[~offered["segment"].astype(str).isin(set(p["excluded_segments"]))]
        blocked = set(p.get("blocked_stores", []))
        if blocked:
            home = ds["accounts"].set_index(ds["accounts"]["account_id"].astype(str))["home_store_id"].astype(str)
            offered = offered[~offered["account_id"].astype(str).map(home).isin(blocked)]
        if cfg["offer"].get("unit") == "sku" and "sku" in offered:
            p["cfg"]["offer"]["skus"] = sorted(offered["sku"].astype(str).unique())
        pay = offer_payload(offered, cfg["offer"], p["experiment_id"] + "-PROD", as_of,
                            cfg["windows"]["treatment_days"], "prod")
        if "allowance_rp" in offered:
            pay["max_discount_rp"] = offered["allowance_rp"].astype(float).round().to_numpy()
        steps = _ladder_days(ctx, cfg)
        if steps:
            pay = wb_segments.as_message(pay)
            due = as_of + pd.Timedelta(days=steps)
            p.setdefault("ladder", []).append({"t0": str(as_of.date()), "due": str(due.date()), "run": run, "sent": False})
        files = {"app_team__offer_payload_RESTRICTED.csv": pay,
                 HOLDOUT_LOG: e[["account_pid", "holdout", "score"]],
                 MAPPING_FILE: pd.DataFrame({"account_pid": e["account_pid"], "account_id": ids})}
        files.update(packs.status_files(
            f"Rollout produksi: {p['category']}",
            [f"- Policy {meta['policy_version']}, penerima {len(pay):,}, holdout {int(e['holdout'].sum()):,}, "
             f"toko diblokir guardrail {len(blocked)}.",
             "- Holdout tidak menerima offer personal; dipakai untuk evaluasi jangka panjang."]))
        if steps:
            files[LADDER_FILE] = pd.DataFrame({"account_id": offered["account_id"].astype(str).to_numpy(),
                                               "allowance_rp": offered.get("allowance_rp", pd.Series(0.0, index=offered.index)).to_numpy(float),
                                               "score": offered["score"].to_numpy(float)})
        ctx.storage.write(run, files)
        contact_policy.record_offer(ctx, run, pay, p["experiment_id"] + "-PROD")
        add_spend(ctx, "production", len(pay), 0.0 if steps else (p.get("face_value_max") or 0.0))
        eligible = scored.loc[scored["eligible"], "account_id"].astype(str)
        eligible = eligible[~global_holdout_mask(eligible, ctx.secret, share)]
        p["fairness"] = fairness_check.check(ctx, ds, lines, as_of, run, eligible, pay["account_id"],
                                             cfg["offer"]["discount_pct"], p.get("face_value_max") or 0.0,
                                             p["experiment_id"] + "-PROD")
        p["drift"] = model_registry.check_drift(ctx, lines, as_of, run, p, scored)
        p.setdefault("rollout_runs", []).append(run)
        p["current_rollout"] = str(as_of.date())
        p["next_rollout"] = str((as_of + pd.Timedelta(days=cfg["windows"]["treatment_days"])).date())
        ctx.log(as_of, "PRODUCTION_ROLLOUT", category=p["category"], recipients=int(len(pay)))


def holdout_evaluations(ctx: EngineContext, lines, as_of, fresh: dict | None = None) -> None:
    every = int(ctx.gov.get("holdout_eval_every_days") or holdout_service.EVAL_EVERY_DAYS)
    if fresh is not None:
        if fresh["through"] is None:
            return
        as_of = min(pd.Timestamp(as_of), pd.Timestamp(fresh["through"]) + pd.Timedelta(days=1))
    evaluated = False
    for p in list(ctx.state["production"]):
        if not p.get("rollout_runs") or not holdout_service.due(p, as_of, every):
            continue
        evaluated = True
        pop = _population(ctx, p)
        res = holdout_service.evaluate(lines, pop[["account_pid", "holdout"]], p["category"], p["since"], as_of,
                                       ctx.secret)
        actions = ["- Evaluasi berikutnya dijadwalkan otomatis oleh mesin."]
        if res["verdict"] == "NEGATIVE":
            actions = ["- Kebijakan dihentikan karena dampak kumulatifnya terhadap kontribusi bersih negatif."]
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
            stop(ctx, as_of, p, "holdout_negative", "dihentikan (holdout negatif)", holdout_service.summary_lines(res))
    if evaluated:
        portfolio(ctx, lines, as_of)


def _population(ctx: EngineContext, p: dict) -> pd.DataFrame:
    return pd.concat([ctx.storage.read_frame(r, HOLDOUT_LOG) for r in p["rollout_runs"]], ignore_index=True)


def portfolio(ctx: EngineContext, lines, as_of) -> None:
    live = [p | {"status": "produksi"} for p in ctx.state["production"]]
    policies = [p | {"population": _population(ctx, p)[["account_pid", "holdout"]]}
                for p in live + ctx.state.get("production_ended", []) if p.get("rollout_runs")]
    if not policies:
        return
    res = holdout_service.portfolio(lines, policies, as_of, ctx.secret)
    res["economics"] = economics_service.economics(lines, holdout_service.merged_population(policies), res["since"],
                                                   as_of, ctx.secret, ctx.state.get("spend"))
    run = ctx.storage.new_run(as_of, "holdout_portfolio")
    md = holdout_service.portfolio_lines(res) + economics_service.summary_lines(res["economics"])
    ctx.storage.write(run, {"holdout_portfolio.json": res, "management__portfolio.md": packs.status_files(
        "Nilai kumulatif personalisasi vs global holdout", md)[packs.SUMMARY]})
    ctx.state["portfolio"] = res
    ctx.log(as_of, "PORTFOLIO_EVAL", verdict=res["verdict"], n_policies=res["n_policies"],
            est=res["per_member"]["est"], ci=res["per_member"]["ci"])


def add_spend(ctx: EngineContext, kind: str, vouchers: int, face_value: float) -> None:
    s = ctx.state.setdefault("spend", {})
    s[f"{kind}_vouchers"] = int(s.get(f"{kind}_vouchers", 0)) + int(vouchers)
    s[f"{kind}_max_rp"] = float(s.get(f"{kind}_max_rp", 0.0)) + float(vouchers) * float(face_value)


def _ladder_days(ctx: EngineContext, cfg: dict) -> int:
    if not winback.is_winback(cfg) or cfg["eligibility"].get("min_lapse_ratio") is None:
        return 0
    return int(wb_segments.rules(ctx.gov)["ladder_days"] or 0)


def ladder_vouchers(ctx: EngineContext, lines: pd.DataFrame, as_of) -> None:
    r = wb_segments.rules(ctx.gov)
    for p in ctx.state["production"]:
        for step in p.get("ladder", []):
            if step["sent"] or as_of < pd.Timestamp(step["due"]):
                continue
            due = pd.Timestamp(step["due"])
            c = ctx.storage.read_frame(step["run"], LADDER_FILE, dtype={"account_id": "string"})
            away = wb_segments.not_returned(lines, c["account_id"], step["t0"], due).to_numpy()
            pick = wb_segments.ladder_pick(c[away], r["min_voucher_rp"], r["budget_per_cycle_rp"])
            cfg = p["cfg"]
            pay = offer_payload(pick.assign(account_pid=pseudonymize(pick["account_id"].astype(str).to_numpy(), ctx.secret)), cfg["offer"], p["experiment_id"] + "-PROD",
                                due, cfg["windows"]["treatment_days"], "prod-v-" + step["t0"])
            pay["max_discount_rp"] = pick["allowance_rp"].round().to_numpy()
            pay["arm"] = arms.VOUCHER
            run = ctx.storage.new_run(as_of, f"production_ladder_{p['category']}")
            ctx.storage.write(run, {"app_team__offer_payload_RESTRICTED.csv": pay, **packs.status_files(
                f"Rollout produksi langkah 2: {p['category']}",
                [f"- Sudah kembali setelah pesan: {int((~away).sum()):,} member.",
                 f"- Voucher dikirim: {len(pay):,} member yang belum kembali."])})
            contact_policy.record_offer(ctx, run, pay, p["experiment_id"] + "-PROD voucher")
            add_spend(ctx, "production", len(pay), float(pick["allowance_rp"].mean()) if len(pick) else 0.0)
            step.update({"sent": True, "voucher_run": run, "vouchers": int(len(pay)), "returned": int((~away).sum())})
            p.setdefault("rollout_runs", []).append(run)
            ctx.log(as_of, "PRODUCTION_LADDER_VOUCHER", category=p["category"], vouchers=int(len(pay)),
                    returned=int((~away).sum()))
