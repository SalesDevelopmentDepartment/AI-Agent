from __future__ import annotations

import pandas as pd

from hp.application import economics_service, holdout_service
from hp.application.engine.contact_policy import PAYLOAD
from hp.application.engine.production import HOLDOUT_LOG
from hp.domain.contact import fatigue
from hp.domain.customer import clv
from hp.domain.experiment.randomization import pseudonymize

REPORT_FILE = "management__executive_summary.md"
RESULT_FILE = "executive_summary.json"


def _policies(storage, state: dict) -> list[dict]:
    live = [p | {"status": "produksi"} for p in state.get("production", [])]
    out = []
    for p in live + state.get("production_ended", []):
        if not p.get("rollout_runs"):
            continue
        pop = pd.concat([storage.read_frame(r, HOLDOUT_LOG) for r in p["rollout_runs"]], ignore_index=True)
        out.append(p | {"population": pop[["account_pid", "holdout"]], "program": state.get("program")})
    return out


def cross_engine(storages, lines: pd.DataFrame, as_of, secret: bytes) -> dict:
    by_engine, every = {}, []
    for st in storages:
        state = st.load_state() or {}
        pol = _policies(st, state)
        if pol:
            name = (pol[0].get("program") or state.get("program") or "promotion")
            for p in pol:
                p["category"] = f"{name}: {p.get('category')}"
            by_engine[name] = holdout_service.portfolio(lines, pol, as_of, secret)
            every += pol
    if not every:
        return {"available": False}
    total = holdout_service.portfolio(lines, every, as_of, secret)
    pop = holdout_service.merged_population(every)
    total["economics"] = economics_service.economics(lines, pop, total["since"], as_of, secret)
    return {"available": True, "total": total, "population": pop,
            "engines": {k: {"n_policies": v["n_policies"], "per_member": v["per_member"], "verdict": v["verdict"],
                            "incremental_total": v["incremental_total"], "n_production": v["n_production"]}
                        for k, v in by_engine.items()}}


def clv_summary(lines: pd.DataFrame, as_of, secret: bytes, population: pd.DataFrame | None = None) -> dict:
    v = clv.value_forecast(lines, as_of)
    ch = clv.frequency_change(lines, as_of)
    out = {"members": int(len(v)), "value_90d": float(v["value_forecast"].sum()),
           "value_per_member": float(v["value_forecast"].mean()) if len(v) else 0.0,
           "declining": int(ch["declining"].sum()), "declining_value": float(
               v.set_index("account_id")["value_forecast"].reindex(ch.loc[ch["declining"], "account_id"]).sum())}
    if population is not None and len(population):
        pid = pd.Series(pseudonymize(v["account_id"].astype(str).to_numpy(), secret), index=v.index)
        hold = pid.map(population.drop_duplicates("account_pid").set_index("account_pid")["holdout"])
        g = v.assign(holdout=hold).dropna(subset=["holdout"]).groupby("holdout")["value_forecast"].mean()
        out["production_vs_holdout"] = {"production": float(g.get(False, float("nan"))),
                                        "holdout": float(g.get(True, float("nan")))}
    return out


def contacts(storages, as_of, window_days: int = 91) -> pd.Series:
    since = pd.Timestamp(as_of) - pd.Timedelta(days=window_days)
    parts = []
    for st in storages:
        for b in (st.load_state() or {}).get("contacts", []):
            if pd.Timestamp(b["start"]) < since or pd.Timestamp(b["start"]) > pd.Timestamp(as_of):
                continue
            parts.append(st.read_frame(b["run"], PAYLOAD, dtype={"account_id": "string"})["account_id"].astype(str))
    return pd.concat(parts).value_counts() if parts else pd.Series(dtype=int)


def optout(storages, accounts: pd.DataFrame, as_of, window_days: int = 91) -> dict:
    return {"window_days": window_days, **fatigue.optout_by_frequency(accounts, contacts(storages, as_of, window_days))}


def _rp(v: float) -> str:
    return f"Rp{v:,.0f}".replace(",", ".")


def report(res: dict, clv_res: dict, opt: dict) -> str:
    md = ["# Ringkasan eksekutif lintas mesin (EXE)", ""]
    if res.get("available"):
        t = res["total"]
        md += holdout_service.portfolio_lines(t) + ["", "## Per mesin", "",
                                                    "| Mesin | Kebijakan | Member produksi | Per member | Total | Kesimpulan |",
                                                    "|---|---|---|---|---|---|"]
        md += [f"| {k} | {e['n_policies']} | {e['n_production']:,} | {_rp(e['per_member']['est'])} | "
               f"{_rp(e['incremental_total']['est'])} | {e['verdict']} |" for k, e in res["engines"].items()]
        md += economics_service.summary_lines(t["economics"])
    else:
        md += ["Belum ada kebijakan produksi di mesin mana pun, sehingga nilai kumulatif belum bisa dihitung."]
    md += ["", "## Nilai pelanggan (CLV 90 hari)", "",
           f"- Perkiraan kontribusi 90 hari ke depan: {_rp(clv_res['value_90d'])} dari {clv_res['members']:,} member "
           f"({_rp(clv_res['value_per_member'])} per member).",
           f"- {clv_res['declining']:,} member frekuensinya turun signifikan; nilai 90 hari mereka "
           f"{_rp(clv_res['declining_value'])}."]
    pv = clv_res.get("production_vs_holdout")
    if pv:
        md.append(f"- CLV rata-rata member produksi {_rp(pv['production'])} vs global holdout {_rp(pv['holdout'])}.")
    md += ["", f"## Opt-out menurut frekuensi kontak ({opt['window_days']} hari)", "",
           "| Kontak | Member | Opt-out |", "|---|---|---|"]
    md += [f"| {b['contacts']} | {b['members']:,} | {b['optout_rate']:.1%} |" for b in opt["buckets"]]
    if opt["slope_per_contact"] == opt["slope_per_contact"]:
        md += ["", f"Kenaikan opt-out per kontak tambahan: {opt['slope_per_contact'] * 100:+.2f} poin "
               f"(SE {opt['se'] * 100:.2f}). Ini korelasi lintas member, bukan efek kausal; batas frekuensi tetap diatur "
               "governance contact_policy."]
    return "\n".join(md) + "\n"
