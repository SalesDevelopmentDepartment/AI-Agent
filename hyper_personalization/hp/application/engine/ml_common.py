from __future__ import annotations

import pandas as pd

from hp.application.engine.context import EngineContext
from hp.domain.ml import discount_arms
from hp.domain.offer import arms

HARD_STOPS = ("SUSPEND_GUARDRAIL",)


def completed(ctx: EngineContext, cat: str) -> list[dict]:
    return [e for e in ctx.state.get("registry", []) if e.get("category") == cat
            and e.get("result") and (e.get("learning") or {}).get("outcomes_run")]


def target_phase(done: list[dict]) -> int:
    return min(3, max(int(e.get("ml_phase") or 1) for e in done) + 1) if done else 1


def discount_history(done: list[dict]) -> list[dict]:
    out = []
    for e in done:
        lr, res = e.get("learning") or {}, e.get("result") or {}
        if lr.get("discount_arms"):
            out += lr["discount_arms"]
        elif lr.get("discount_pct") is not None and res.get("est") is not None:
            out.append({"discount_pct": lr["discount_pct"], "est": res["est"], "ci": res.get("ci")})
    return out


def champion(ctx: EngineContext, cat: str) -> dict | None:
    return next((p for p in ctx.state.get("production", []) if p.get("category") == cat), None)


def slice_for(ctx: EngineContext, role: str, share: float, cat: str) -> dict | None:
    if float(share or 0) <= 0 or champion(ctx, cat) is None:
        return None
    if role == "experiment":
        return {"share": float(share), "keep": "challenger"}
    a = ctx.state.get("active") or {}
    return {"share": float(share), "keep": "champion"} if a.get("category") == cat else None


def excluded(ctx: EngineContext, ml: dict | None, cat: str, ex: dict | None = None) -> dict:
    ex = ctx.state["excluded"] if ex is None else ex
    if not ml or cat not in ex:
        return ex
    done = completed(ctx, cat)
    last = max(int(e.get("ml_phase") or 1) for e in done) if done else 0
    hard = any((e.get("result") or {}).get("decision") in HARD_STOPS for e in done)
    rounds = sum(1 for e in done if int(e.get("ml_phase") or 1) == 3)
    again = int(ml["phase"]) == 3 and last == 3 and rounds < int(ml["rules"]["bandit_rounds"])
    if (int(ml["phase"]) > last or again) and not hard:
        return {k: v for k, v in ex.items() if k != cat}
    return ex


def assign_discounts(ctx: EngineContext, ml: dict | None, mapping: pd.DataFrame, plan: dict, exp_id: str) -> pd.DataFrame:
    sh = (ml or {}).get("discount_shares")
    if not sh:
        return mapping
    mapping = mapping.assign(discount_pct=discount_arms.assign(mapping["account_id"], sh, ctx.secret, exp_id))
    base = float(plan["cfg"]["offer"]["discount_pct"] or 0)
    if base > 0:
        plan["face_value_max"] = plan["face_value_max"] * float(mapping["discount_pct"].max()) / base
    return mapping


def record(ctx: EngineContext, exp_id: str, ml: dict | None, cat: str, share: float) -> None:
    e = next((x for x in ctx.state.get("registry", []) if x["experiment_id"] == exp_id), None)
    if e is not None and ml:
        e["ml_phase"] = int(ml["phase"]) or 1
    champ, a = champion(ctx, cat), ctx.state.get("active") or {}
    if champ is not None and a.get("ml") is not None:
        a["ml"]["challenger_of"] = champ["experiment_id"]
        a["ml"]["challenger_share"] = float(share)


def rp(v: float) -> str:
    return ("-" if v < 0 else "") + f"Rp{abs(v):,.0f}"


def outcome_lines(ml: dict, stage: int) -> list[str]:
    out = []
    if ml.get("challenger_of"):
        out.append(f"- Penantang bagi juara {ml['challenger_of']} pada {ml['challenger_share']:.0%} member; "
                   "menggantikan juara hanya bila batas bawah efeknya melebihi estimasi juara.")
    ec = ml.get("early_check") if stage == 1 else None
    if ec:
        verdict = "kemungkinan lolos" if ec.get("ok") else "belum lolos"
        detail = (f"; separuh atas {rp(ec['top_half_effect'])}, separuh bawah {rp(ec['bottom_half_effect'])} per member"
                  if ec.get("top_half_effect") is not None else "")
        out.append(f"- Pengecekan awal Fase {ec['next_phase']} dari data gelombang 1: {verdict}"
                   f"{' (' + ec['reason'] + ')' if ec.get('reason') else ''}{detail}. Keputusan resmi tetap setelah "
                   "fase ini selesai.")
    u = ml.get("uplift_validation")
    if u:
        out.append(f"- Model uplift: {'dipakai' if u.get('ok') else 'belum dipakai, ' + u.get('reason', '')}"
                   + (f"; separuh atas {rp(u['top_half_effect'])}, separuh bawah {rp(u['bottom_half_effect'])} "
                      f"per member" if u.get("top_half_effect") is not None else "") + ".")
    if ml.get("discount_shares"):
        out.append("- Porsi diskon (Thompson sampling): " + ", ".join(
            f"{k.replace('diskon_', '')}% {v:.0%}" for k, v in sorted(ml["discount_shares"].items())) + ".")
    return out


def discount_table(ctx: EngineContext, df: pd.DataFrame, a: dict) -> list[str]:
    _, mp = ctx.assignment()
    if "discount_pct" not in mp:
        return []
    arm_of = mp.set_index("account_pid")["discount_pct"].map(discount_arms.arm)
    res = arms.compare(df, arm_of)
    if not res.get("available"):
        return []
    a["discount_results"] = [{"discount_pct": int(k.split("_")[1]), "est": v["est"], "ci": v["ci"], "n": v["n"]}
                             for k, v in res["arms"].items()]
    e = next((x for x in ctx.state.get("registry", []) if x["experiment_id"] == a["experiment_id"]), None)
    if e is not None:
        e.setdefault("learning", {})["discount_arms"] = a["discount_results"]
    out = ["", "| Diskon | Penerima | Margin bersih vs kontrol / member | CI 95% |", "|---|---|---|---|"]
    return out + [f"| {r['discount_pct']}% | {r['n']:,} | {rp(r['est'])} | {rp(r['ci'][0])} s.d. {rp(r['ci'][1])} |"
                  for r in sorted(a["discount_results"], key=lambda r: r["discount_pct"])]
