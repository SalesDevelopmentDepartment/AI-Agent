from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from hp.application import action_pack_service as packs
from hp.application import fairness_service, holdout_service, planning_service
from hp.application.dataset_service import account_profile, build_outcomes, build_targeting, offer_skus
from hp.application.guardrail_service import monitor, summary_lines
from hp.application.ports import EngineStorage, FeedbackSource, InventorySource
from hp.application.reports.evaluation_report import render_report
from hp.domain.engine.state import new_state
from hp.domain.experiment.decision import DECISIONS, decide
from hp.domain.experiment.estimation import estimate
from hp.domain.experiment.holdout import global_holdout_mask
from hp.domain.experiment.randomization import assign, hmac_uniform, pseudonymize
from hp.domain.offer.payloads import offer_payload
from hp.domain.planning.rules import data_gates, next_non_ramadan_start
from hp.domain.shared.calendar import overlaps_ramadan

ASSIGNMENT_FILE = "experiment_assignment.csv"
MAPPING_FILE = "id_mapping_RESTRICTED.csv"


class DecisionEngine:
    def __init__(self, storage: EngineStorage, base_cfg: dict, gov: dict, secret: bytes,
                 inventory: InventorySource | None = None, feedback: FeedbackSource | None = None):
        self.storage, self.base_cfg, self.gov, self.secret = storage, base_cfg, gov, secret
        self.inventory, self.feedback = inventory, feedback
        self.state = storage.load_state() or new_state()

    def save(self) -> None:
        self.storage.save_state(self.state)

    def _log(self, as_of, event: str, **kw) -> None:
        self.state["history"].append({"date": str(pd.Timestamp(as_of).date()), "event": event, **kw})

    def step(self, ds: dict, lines: pd.DataFrame, prep_info: dict, as_of, outcome_transform=None) -> dict:
        as_of = pd.Timestamp(as_of)
        s = self.state["status"]
        if s == "IDLE":
            if self.state.get("next_check") and as_of < pd.Timestamp(self.state["next_check"]):
                out = {"action": "WAIT", "until": self.state["next_check"]}
            else:
                out = self._plan_and_launch(ds, lines, prep_info, as_of)
        elif s in ("RUNNING_STAGE1", "RUNNING_STAGE2", "WAIT_COHORT2"):
            guard = self._monitor(ds, as_of)
            if guard["suspend"]:
                out = self._suspend(as_of, guard)
            elif s == "WAIT_COHORT2":
                out = self._maybe_launch_cohort2(ds, lines, as_of)
            else:
                out = self._maybe_evaluate(ds, lines, as_of, outcome_transform)
        else:
            raise RuntimeError(f"State tidak dikenal: {s}")
        self._production_rollouts(ds, lines, as_of)
        self._holdout_evaluations(lines, as_of)
        self.save()
        return out

    def _plan_and_launch(self, ds, lines, prep_info, as_of) -> dict:
        ident = prep_info.get("identity_share_sales")
        if ident is None:
            pos = lines["net_sales"] > 0
            ident = float(lines.loc[lines["identified"] & pos, "net_sales"].sum() / lines.loc[pos, "net_sales"].sum())
        fails = data_gates(prep_info, ident, self.gov)
        plan = planning_service.plan_cycle(ds, lines, self.base_cfg, self.gov, as_of, self.secret,
                                           self.state["excluded"], fails)
        run = self.storage.new_run(as_of, "plan")
        cand = plan["candidates"]
        if isinstance(cand, pd.DataFrame) and len(cand):
            self.storage.write(run, {"data_science__category_candidates.csv": cand})
        if plan["status"] != "GO":
            nxt = plan.get("next_start") or str((as_of + pd.Timedelta(days=28)).date())
            self.state["next_check"] = nxt
            self.storage.write(run, packs.status_files(
                f"Keputusan mesin: {plan['status']}",
                [f"- {r}" for r in plan["reasons"]]
                + [f"- Mesin memeriksa ulang pada {nxt}.",
                   "- Lihat `data_science__category_candidates.csv` untuk alasan per kategori."]))
            self._log(as_of, plan["status"], reasons=plan["reasons"], next_check=nxt)
            return {"action": plan["status"], "reasons": plan["reasons"], "next_check": nxt, "dir": run}

        self.state["cycle"] += 1
        cfg = plan["cfg"]
        exp_id = f"{cfg['experiment_id']}-C{self.state['cycle']:02d}-{plan['category'].upper()}"
        cfg["experiment_id"] = exp_id
        scored, meta = build_targeting(ds, lines, cfg, as_of, self.secret)
        e = scored[scored["eligible"]].reset_index(drop=True)
        unit = cfg.get("randomization_unit", "account_id")
        asg = assign(e, cfg["design"]["selected"], exp_id, self.secret, meta["policy_version"],
                     str(as_of.date()), unit_col=unit)
        u = hmac_uniform(e[unit].astype(str).to_numpy(), self.secret, f"{exp_id}|cohort")
        asg["cohort"] = np.where(u < 0.5, 1, 2)
        mapping = pd.DataFrame({"account_id": e["account_id"], "account_pid": asg["account_pid"]})
        self.storage.write(run, {ASSIGNMENT_FILE: asg, MAPPING_FILE: mapping})
        post = meta["derived_post_days"]
        c1_end = as_of + pd.Timedelta(days=cfg["windows"]["treatment_days"] + post)
        self.state["active"] = {"experiment_id": exp_id, "category": plan["category"], "cfg": cfg,
                                "plan_dir": run, "post_days": post, "t0_c1": str(as_of.date()),
                                "c1_end": str(c1_end.date()), "t0_c2": None, "c2_end": None,
                                "policy_version": meta["policy_version"], "face_value_max": plan["face_value_max"],
                                "design_row": plan["design_row"], "rationale": plan["rationale"]}
        self.state["status"] = "RUNNING_STAGE1"
        self.state["next_check"] = None
        self._launch_cohort(ds, lines, 1, as_of, c1_end, run)
        recipients = asg.loc[asg["z_offer"] == 1, ["account_pid"]].merge(mapping, on="account_pid")["account_id"]
        self.state["active"]["fairness"] = self._fairness(
            ds, lines, as_of, run, e["account_id"], recipients, cfg["offer"]["discount_pct"], plan["face_value_max"],
            exp_id)
        self._log(as_of, "LAUNCH", experiment_id=exp_id, category=plan["category"],
                  discount_pct=cfg["offer"]["discount_pct"], design=plan["design_row"]["design"],
                  n_accounts=int(len(asg)), evaluate_on=str(c1_end.date()))
        return {"action": "LAUNCH", "experiment_id": exp_id, "rationale": plan["rationale"], "dir": run}

    def _assignment(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        run = self.state["active"]["plan_dir"]
        asg = self.storage.read_frame(run, ASSIGNMENT_FILE)
        mp = self.storage.read_frame(run, MAPPING_FILE, dtype={"account_id": "string"})
        return asg, mp

    def _monitor(self, ds, as_of) -> dict:
        a = self.state["active"]
        asg, mp = self._assignment()
        result = monitor(assignment=asg.merge(mp, on="account_pid")[["account_id", "z_offer"]],
                         test_skus=offer_skus(ds, a["cfg"]), start=a["t0_c1"], as_of=as_of,
                         thresholds=self.gov.get("guardrails", {}), inventory=self.inventory, feedback=self.feedback)
        before = set(a.get("blocked_stores", []))
        new = sorted(set(result["blocked_stores"]) - before)
        a["blocked_stores"] = sorted(before | set(new))
        a["guardrail"] = result
        if new:
            run = self.storage.new_run(as_of, "guardrail")
            files = {"app_team__blocked_stores.csv": pd.DataFrame({"store_id": new})}
            files.update(packs.status_files(
                "Guardrail: toko diblokir dari offer baru",
                summary_lines(result) + ["- Account di toko ini tetap dihitung dalam analisis ITT.",
                                         "- App team tidak mengirim offer baru ke member dengan toko utama di atas."]))
            self.storage.write(run, files)
            self._log(as_of, "GUARDRAIL_STORE_BLOCK", experiment_id=a["experiment_id"], stores=new)
        if result["unmonitored"] and a.get("unmonitored") != result["unmonitored"]:
            self._log(as_of, "GUARDRAIL_UNMONITORED", experiment_id=a["experiment_id"], guardrails=result["unmonitored"])
        a["unmonitored"] = result["unmonitored"]
        return result

    def _suspend(self, as_of, guard: dict) -> dict:
        dec = {"code": "SUSPEND_GUARDRAIL",
               "penjelasan": DECISIONS["SUSPEND_GUARDRAIL"] + " Pelanggaran: " + "; ".join(guard["suspend"]) + ".",
               "guardrail_breaches": guard["suspend"]}
        report = "\n".join(["# Pemantauan guardrail", ""] + summary_lines(guard)) + "\n"
        return self._finalize(as_of, dec, report, self.storage.new_run(as_of, "guardrail_suspend"))

    def _launch_cohort(self, ds, lines, cohort: int, t0, eval_date, run: str) -> None:
        a = self.state["active"]
        asg, mp = self._assignment()
        cg = asg[asg["cohort"] == cohort].merge(mp, on="account_pid")
        rec = cg[cg["z_offer"] == 1]
        blocked = set(a.get("blocked_stores", []))
        if blocked:
            home = ds["accounts"].set_index(ds["accounts"]["account_id"].astype(str))["home_store_id"].astype(str)
            rec = rec[~rec["account_id"].astype(str).map(home).isin(blocked)]
        self.storage.write(run, packs.launch_files(
            exp_id=a["experiment_id"], cohort=cohort, cfg=a["cfg"], recipients=rec, experiment_accounts=cg,
            accounts=ds["accounts"], lines=lines, t0=t0, eval_date=eval_date, face_value_max=a["face_value_max"],
            rationale=a["rationale"], design_row=a["design_row"]))

    def _outcomes(self, lines, cohorts: list[int], outcome_transform) -> pd.DataFrame:
        a = self.state["active"]
        asg, _ = self._assignment()
        parts = []
        for c in cohorts:
            t0 = a["t0_c1"] if c == 1 else a["t0_c2"]
            parts.append(build_outcomes(lines, asg[asg["cohort"] == c], a["cfg"], t0, a["post_days"], self.secret))
        df = pd.concat(parts, ignore_index=True)
        return outcome_transform(df) if outcome_transform else df

    def _maybe_evaluate(self, ds, lines, as_of, outcome_transform) -> dict:
        a = self.state["active"]
        stage = 1 if self.state["status"] == "RUNNING_STAGE1" else 2
        due = pd.Timestamp(a["c1_end"] if stage == 1 else a["c2_end"])
        if as_of < due:
            return {"action": "WAIT", "experiment_id": a["experiment_id"], "stage": stage, "evaluate_on": str(due.date())}
        an = a["cfg"]["analysis"]
        df = self._outcomes(lines, [1] if stage == 1 else [1, 2], outcome_transform)
        res = estimate(df, an["alpha"], an["n_stages"], stage, an.get("winsor_cap"), an.get("n_bootstrap", 0))
        dec = decide(res["primary"], an["hurdle_per_account"], an["target_ci_halfwidth"],
                     a.get("guardrail", {}).get("suspend", []), stage,
                     an["n_stages"], an.get("min_effect_of_interest"))
        run = self.storage.new_run(as_of, f"eval_stage{stage}")
        report = render_report(res, dec, f"Evaluasi {a['experiment_id']} tahap {stage}")
        self._log(as_of, f"EVALUATE_STAGE{stage}", experiment_id=a["experiment_id"], decision=dec["code"],
                  theta_H_net=res["primary"]["est"], ci=list(res["primary"]["ci"]))
        if dec["code"] == "CONTINUE_TO_NEXT_STAGE":
            self.storage.write(run, packs.decision_files(
                exp_id=a["experiment_id"], code=dec["code"], explanation=dec["penjelasan"], report_md=report,
                next_actions=["Mesin meluncurkan cohort 2 dengan policy dan assignment yang sama."]))
            self.state["status"] = "WAIT_COHORT2"
            return {"action": "CONTINUE", **self._maybe_launch_cohort2(ds, lines, as_of)}
        if dec["code"] == "STOP_EARLY_EFFICACY":
            dec = decide(res["primary"], an["hurdle_per_account"], an["target_ci_halfwidth"], [], 2, 2,
                         an.get("min_effect_of_interest"))
        elif dec["code"] == "STOP_EARLY_HARM":
            dec = {**dec, "code": "STOP_NEGATIVE", "penjelasan": DECISIONS["STOP_NEGATIVE"]}
        return self._finalize(as_of, dec, report, run)

    def _maybe_launch_cohort2(self, ds, lines, as_of) -> dict:
        a = self.state["active"]
        days = a["cfg"]["windows"]["treatment_days"] + a["post_days"]
        if self.gov.get("exclude_ramadan_windows", True) and overlaps_ramadan(as_of, as_of + pd.Timedelta(days=days)):
            nxt = next_non_ramadan_start(as_of, days)
            self.state["status"] = "WAIT_COHORT2"
            if as_of < nxt:
                return {"action": "WAIT_COHORT2", "until": str(nxt.date())}
        end = as_of + pd.Timedelta(days=days)
        a.update({"t0_c2": str(as_of.date()), "c2_end": str(end.date())})
        run = self.storage.new_run(as_of, "launch_cohort2")
        self._launch_cohort(ds, lines, 2, as_of, end, run)
        self.state["status"] = "RUNNING_STAGE2"
        self._log(as_of, "LAUNCH_COHORT2", experiment_id=a["experiment_id"], evaluate_on=str(end.date()))
        return {"action": "LAUNCH_COHORT2", "evaluate_on": str(end.date()), "dir": run}

    def _finalize(self, as_of, dec, report, run) -> dict:
        a = self.state["active"]
        code = dec["code"]
        nxt = self._apply_outcome(code, a, as_of)
        nxt.append("Mesin merencanakan siklus berikutnya pada pemanggilan berikutnya.")
        self.storage.write(run, packs.decision_files(
            exp_id=a["experiment_id"], code=code, explanation=dec["penjelasan"], report_md=report,
            next_actions=nxt, warning=dec.get("peringatan_presisi")))
        self._log(as_of, "DECISION", experiment_id=a["experiment_id"], decision=code)
        self.state["status"], self.state["active"] = "IDLE", None
        return {"action": "DECISION", "decision": code, "dir": run}

    def _apply_outcome(self, code: str, a: dict, as_of) -> list[str]:
        c, d = a["category"], a["cfg"]["offer"]["discount_pct"]
        ex = self.state["excluded"]
        if code == "SUSPEND_GUARDRAIL":
            ex[c] = "ALL"
            return [f"App team: hentikan semua offer eksperimen {a['experiment_id']} mulai hari ini.",
                    f"Kategori '{c}' dihentikan untuk promo personal karena guardrail dilanggar.",
                    "Account yang sudah diacak tetap dianalisis secara ITT untuk catatan audit."]
        if code == "SCALE_UP_CONTROLLED":
            ex[c] = "ALL"
            self.state["production"].append({"category": c, "cfg": a["cfg"], "since": str(as_of.date()),
                                             "face_value_max": a["face_value_max"],
                                             "next_rollout": str(as_of.date()), "experiment_id": a["experiment_id"]})
            return [f"Policy {a['policy_version']} untuk '{c}' masuk produksi terkontrol dengan global holdout "
                    f"{self.gov['global_holdout_share']:.0%}; paket rollout dibuat otomatis setiap "
                    f"{a['cfg']['windows']['treatment_days']} hari.",
                    "Business case memakai batas bawah CI, bukan estimasi titik."]
        if code == "REDESIGN_BELOW_HURDLE":
            ex.setdefault(c, [])
            if ex[c] != "ALL":
                ex[c].append(d)
            return [f"Kombinasi {c}/{d}% dikeluarkan; mesin mencoba level diskon lain atau kategori lain."]
        if code == "UNDERPOWERED":
            r = self.state["underpowered_retries"].get(c, 0) + 1
            self.state["underpowered_retries"][c] = r
            if r > self.gov["max_underpowered_retries"]:
                ex[c] = "ALL"
                return [f"Batas percobaan underpowered untuk '{c}' tercapai; kategori dikeluarkan."]
            return ["Eksperimen baru yang terpisah akan direncanakan (bukan perpanjangan)."]
        ex[c] = "ALL"
        return [f"Kategori '{c}' dihentikan untuk promo personal; mesin memilih kategori lain."]

    def _production_rollouts(self, ds, lines, as_of) -> None:
        for p in self.state["production"]:
            if as_of < pd.Timestamp(p["next_rollout"]):
                continue
            cfg = copy.deepcopy(p["cfg"])
            cfg["eligibility"]["global_holdout_share"] = None
            scored, meta = build_targeting(ds, lines, cfg, as_of, self.secret)
            e = scored[scored["eligible"] & (scored["s_flag"] == 1)].copy()
            ids = e["account_id"].astype(str).to_numpy()
            e["holdout"] = global_holdout_mask(ids, self.secret, self.gov["global_holdout_share"])
            e["account_pid"] = pseudonymize(ids, self.secret)
            run = self.storage.new_run(as_of, f"production_{p['category']}")
            pay = offer_payload(e[~e["holdout"]], cfg["offer"], p["experiment_id"] + "-PROD", as_of,
                                cfg["windows"]["treatment_days"], "prod")
            files = {"app_team__offer_payload_RESTRICTED.csv": pay,
                     "global_holdout_log.csv": e[["account_pid", "holdout", "score"]]}
            files.update(packs.status_files(
                f"Rollout produksi: {p['category']}",
                [f"- Policy {meta['policy_version']}, penerima {len(pay):,}, holdout {int(e['holdout'].sum()):,}.",
                 "- Holdout tidak menerima offer personal; dipakai untuk evaluasi jangka panjang."]))
            self.storage.write(run, files)
            eligible = scored.loc[scored["eligible"], "account_id"].astype(str)
            eligible = eligible[~global_holdout_mask(eligible, self.secret, self.gov["global_holdout_share"])]
            p["fairness"] = self._fairness(ds, lines, as_of, run, eligible, pay["account_id"],
                                           cfg["offer"]["discount_pct"], p.get("face_value_max") or 0.0,
                                           p["experiment_id"] + "-PROD")
            p.setdefault("rollout_runs", []).append(run)
            p["next_rollout"] = str((as_of + pd.Timedelta(days=cfg["windows"]["treatment_days"])).date())
            self._log(as_of, "PRODUCTION_ROLLOUT", category=p["category"], recipients=int(len(pay)))

    def _holdout_evaluations(self, lines, as_of) -> None:
        every = int(self.gov.get("holdout_eval_every_days") or holdout_service.EVAL_EVERY_DAYS)
        for p in list(self.state["production"]):
            if not p.get("rollout_runs") or not holdout_service.due(p, as_of, every):
                continue
            pop = pd.concat([self.storage.read_frame(r, "global_holdout_log.csv") for r in p["rollout_runs"]],
                            ignore_index=True)
            res = holdout_service.evaluate(lines, pop[["account_pid", "holdout"]], p["category"], p["since"], as_of,
                                           self.secret)
            actions = ["- Evaluasi berikutnya dijadwalkan otomatis oleh mesin."]
            if res["verdict"] == "NEGATIVE":
                self.state["production"].remove(p)
                actions = [f"- **App team**: hentikan rollout produksi kategori {p['category']} mulai hari ini.",
                           "- Kebijakan dihentikan karena dampak kumulatifnya terhadap kontribusi bersih negatif."]
            run = self.storage.new_run(as_of, f"holdout_{p['category']}")
            files = {"holdout_evaluation.json": res}
            files.update(packs.status_files(f"Evaluasi global holdout: {p['category']}",
                                            holdout_service.summary_lines(res) + actions))
            self.storage.write(run, files)
            p["holdout_last_eval"] = str(pd.Timestamp(as_of).date())
            p.setdefault("holdout_results", []).append(
                {"as_of": res["as_of"], "verdict": res["verdict"], "est": res["total"]["est"],
                 "ci": res["total"]["ci"], "waiting_for_discount": res["waiting_for_discount"]})
            self._log(as_of, "HOLDOUT_EVAL", category=p["category"], verdict=res["verdict"],
                      est=res["total"]["est"], ci=res["total"]["ci"], waiting_for_discount=res["waiting_for_discount"])
            if res["verdict"] == "NEGATIVE":
                self._log(as_of, "PRODUCTION_STOP", category=p["category"], reason="holdout_negative")

    def _fairness(self, ds, lines, as_of, run, eligible_ids, recipient_ids, discount_pct, face_value, ref) -> dict:
        attrs = fairness_service.attributes(ds["accounts"], ds.get("stores"), account_profile(lines, as_of), as_of)
        r = fairness_service.report(attrs, eligible_ids, recipient_ids, discount_pct, face_value,
                                    self.gov.get("fairness", {}))
        md = "\n".join([f"# Fairness: {ref}", ""] + fairness_service.summary_lines(r)) + "\n"
        self.storage.write(run, {"data_science__fairness.csv": r["table"], "management__fairness.md": md})
        self._log(as_of, "FAIRNESS_CHECK", ref=ref, overall_access_rate=r["overall_access_rate"], flags=r["flags"])
        return {"as_of": str(pd.Timestamp(as_of).date()), "overall_access_rate": r["overall_access_rate"],
                "flags": r["flags"], "uniform_discount_depth": r["uniform_discount_depth"]}

