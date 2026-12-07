from __future__ import annotations

import pandas as pd

from hp.application import action_pack_service as packs
from hp.application.engine import contact_policy, production
from hp.application.engine.context import EngineContext
from hp.domain.ml import discount_arms
from hp.domain.offer import arms
from hp.domain.offer import ladder as rules_
from hp.domain.offer.payloads import offer_payload

STEP1 = {rules_.WINBACK: "pesan tanpa voucher", rules_.SKU: "pengingat SKU rutin tanpa diskon"}
GONE = {rules_.WINBACK: "Sudah kembali setelah pesan", rules_.SKU: "Sudah membeli SKU setelah pengingat"}


def days(ctx: EngineContext, cfg: dict) -> int:
    return rules_.days(ctx.gov, cfg)


def message_step(ctx: EngineContext, files: dict, cohort: int, t0) -> bool:
    a = ctx.active
    r = rules_.rules(ctx.gov, a["cfg"])
    if not r or not r["days"]:
        return False
    pay = rules_.as_message(files[contact_policy.PAYLOAD], r["kind"])
    files[contact_policy.PAYLOAD] = pay
    due = pd.Timestamp(t0) + pd.Timedelta(days=r["days"])
    a.setdefault("ladder", []).append({"cohort": int(cohort), "t0": str(pd.Timestamp(t0).date()),
                                       "due": str(due.date()), "sent": False})
    files[packs.SUMMARY] += (f"- **Bertahap**: langkah 1 {STEP1[r['kind']]} ke {len(pay):,} member; voucher hanya untuk "
                             f"yang belum {'kembali' if r['kind'] == rules_.WINBACK else 'membeli'} pada {due:%Y-%m-%d}.\n")
    return True


def maybe_send(ctx: EngineContext, ds, lines: pd.DataFrame, as_of) -> None:
    a = ctx.active
    if not a:
        return
    for step in a.get("ladder", []):
        if step["sent"] or as_of < pd.Timestamp(step["due"]):
            continue
        _send(ctx, lines, as_of, a, step)


def _send(ctx: EngineContext, lines: pd.DataFrame, as_of, a: dict, step: dict) -> None:
    r = rules_.rules(ctx.gov, a["cfg"])
    asg, mp = ctx.assignment()
    g = asg[(asg["cohort"] == step["cohort"]) & (asg["z_offer"] == 1)].merge(mp, on="account_pid")
    due = pd.Timestamp(step["due"])
    out = rules_.away(lines, g, r["kind"], step["t0"], due).to_numpy()
    g = g[out].assign(score=g.loc[out, "targeting_score"] if "targeting_score" in g else 0.0)
    chosen = rules_.pick(g, r)
    cfg = a["cfg"]
    pay = offer_payload(chosen, cfg["offer"], a["experiment_id"], due, cfg["windows"]["treatment_days"],
                        f"{step['cohort']}v")
    if r["kind"] == rules_.WINBACK:
        pay["max_discount_rp"] = chosen["allowance_rp"].round().to_numpy()
    pay["arm"] = arms.VOUCHER
    if "discount_pct" in chosen:
        pay["arm"] = chosen["discount_pct"].map(discount_arms.arm).to_numpy()
    run = ctx.storage.new_run(as_of, f"ladder_cohort{step['cohort']}")
    gone, skipped = int((~out).sum()), int(len(g) - len(chosen))
    ctx.storage.write(run, {contact_policy.PAYLOAD: pay, **packs.status_files(
        f"Langkah 2 voucher {a['experiment_id']} cohort {step['cohort']}",
        [f"- {GONE[r['kind']]}: {gone:,} member (tanpa voucher).",
         f"- Voucher dikirim: {len(pay):,} member.",
         f"- Tidak dikirim (nilai voucher terlalu kecil atau di luar anggaran): {skipped:,}."])})
    contact_policy.record_offer(ctx, run, pay, f"{a['experiment_id']} cohort {step['cohort']} voucher")
    face = float(chosen["allowance_rp"].mean()) if r["kind"] == rules_.WINBACK and len(chosen) else a["face_value_max"]
    production.add_spend(ctx, "experiment", len(pay), face)
    step.update({"sent": True, "run": run, "vouchers": int(len(pay)), "returned": gone, "below_min": skipped})
    ctx.log(as_of, "LADDER_VOUCHER", experiment_id=a["experiment_id"], cohort=step["cohort"], vouchers=int(len(pay)),
            returned=gone, below_min=skipped, kind=r["kind"])


def summary_md(a: dict) -> list[str]:
    sent = [s for s in a.get("ladder", []) if s.get("sent")]
    if not sent:
        return []
    return ["", "## Bertahap", "",
            f"- Tanpa voucher (sudah {'kembali' if 'winback' in str(a['cfg'].get('program')) else 'membeli'} "
            f"setelah langkah 1): {sum(s['returned'] for s in sent):,} member.",
            f"- Voucher langkah 2: {sum(s['vouchers'] for s in sent):,} member."]
