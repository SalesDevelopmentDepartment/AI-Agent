from __future__ import annotations

import pandas as pd

from hp.application import action_pack_service as packs
from hp.application.engine import contact_policy, production
from hp.application.engine.context import EngineContext
from hp.domain.offer import arms
from hp.domain.offer.payloads import offer_payload
from hp.domain.winback import policy as winback
from hp.domain.winback import segments


def days(ctx: EngineContext, cfg: dict) -> int:
    if not winback.is_winback(cfg) or cfg["eligibility"].get("min_lapse_ratio") is None:
        return 0
    return int(segments.rules(ctx.gov)["ladder_days"] or 0)


def message_step(ctx: EngineContext, files: dict, cohort: int, t0) -> bool:
    a = ctx.active
    n = days(ctx, a["cfg"])
    if not n:
        return False
    pay = segments.as_message(files[contact_policy.PAYLOAD])
    files[contact_policy.PAYLOAD] = pay
    due = pd.Timestamp(t0) + pd.Timedelta(days=n)
    a.setdefault("ladder", []).append({"cohort": int(cohort), "t0": str(pd.Timestamp(t0).date()),
                                       "due": str(due.date()), "sent": False})
    files[packs.SUMMARY] += (f"- **Bertahap**: langkah 1 pesan tanpa voucher ke {len(pay):,} member; voucher hanya untuk "
                             f"yang belum kembali pada {due:%Y-%m-%d}, nilainya mengikuti nilai member.\n")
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
    r = segments.rules(ctx.gov)
    asg, mp = ctx.assignment()
    g = asg[(asg["cohort"] == step["cohort"]) & (asg["z_offer"] == 1)].merge(mp, on="account_pid")
    due = pd.Timestamp(step["due"])
    away = segments.not_returned(lines, g["account_id"], step["t0"], due).to_numpy()
    g = g[away].assign(score=g.loc[away, "targeting_score"] if "targeting_score" in g else 0.0)
    if "allowance_rp" not in g:
        g["allowance_rp"] = 0.0
    pick = segments.ladder_pick(g, r["min_voucher_rp"], r["budget_per_cycle_rp"])
    cfg = a["cfg"]
    pay = offer_payload(pick, cfg["offer"], a["experiment_id"], due, cfg["windows"]["treatment_days"],
                        f"{step['cohort']}v")
    pay["max_discount_rp"] = pick["allowance_rp"].round().to_numpy()
    pay["arm"] = arms.VOUCHER
    run = ctx.storage.new_run(as_of, f"ladder_cohort{step['cohort']}")
    returned, small = int((~away).sum()), int(len(g) - len(pick))
    ctx.storage.write(run, {contact_policy.PAYLOAD: pay, **packs.status_files(
        f"Langkah 2 voucher {a['experiment_id']} cohort {step['cohort']}",
        [f"- Sudah kembali setelah pesan: {returned:,} member (tanpa voucher).",
         f"- Voucher dikirim: {len(pay):,} member, nilai maks. rata-rata Rp{pick['allowance_rp'].mean() if len(pick) else 0:,.0f}.",
         f"- Tidak dikirim karena nilai voucher < Rp{r['min_voucher_rp']:,.0f} atau di luar anggaran: {small:,}."])})
    contact_policy.record_offer(ctx, run, pay, f"{a['experiment_id']} cohort {step['cohort']} voucher")
    production.add_spend(ctx, "experiment", len(pay), float(pick["allowance_rp"].mean()) if len(pick) else 0.0)
    step.update({"sent": True, "run": run, "vouchers": int(len(pay)), "returned": returned, "below_min": small})
    ctx.log(as_of, "LADDER_VOUCHER", experiment_id=a["experiment_id"], cohort=step["cohort"], vouchers=int(len(pay)),
            returned=returned, below_min=small)
