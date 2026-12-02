from __future__ import annotations

import pandas as pd

from hp.domain.experiment.estimation import stratum_effect
from hp.domain.experiment.randomization import pseudonymize
from hp.domain.sales.transactions import account_window_sum
from hp.domain.winback.policy import category_lines

Z95 = 1.96
EVAL_EVERY_DAYS = 28
MIN_DAYS = 28


def _effect(lp: pd.DataFrame, pop: pd.DataFrame, since, as_of, pre_start) -> dict:
    y = account_window_sum(lp, pop["account_pid"], since, as_of, id_col="account_pid")
    x = account_window_sum(lp, pop["account_pid"], pre_start, since, id_col="account_pid")
    r = stratum_effect(pop["account_pid"].map(y).to_numpy(), pop["account_pid"].map(x).to_numpy(),
                       (~pop["holdout"]).astype(int).to_numpy())
    r["ci"] = [r["est"] - Z95 * r["se"], r["est"] + Z95 * r["se"]]
    return r


def _population(population: pd.DataFrame) -> pd.DataFrame:
    pop = population.drop_duplicates("account_pid").copy()
    pop["holdout"] = pop["holdout"].astype(str).str.lower().isin(["true", "1"])
    return pop


def _pseudonymous_lines(lines: pd.DataFrame, secret: bytes) -> pd.DataFrame:
    known = lines["account_id"].notna()
    ids = lines.loc[known, "account_id"].unique()
    pid = pd.Series(pseudonymize(ids, secret), index=ids)
    lp = lines.loc[known, ["account_id", "ts", "contribution", "category", "discount_total"]].copy()
    lp["account_pid"] = lp["account_id"].map(pid)
    return lp


def _verdict(ci) -> str:
    return "NEGATIVE" if ci[1] < 0 else "POSITIVE" if ci[0] > 0 else "INCONCLUSIVE"


def evaluate(lines: pd.DataFrame, population: pd.DataFrame, category: str, since, as_of, secret: bytes) -> dict:
    since, as_of = pd.Timestamp(since), pd.Timestamp(as_of)
    pre_start = since - (as_of - since)
    pop = _population(population)
    lp = _pseudonymous_lines(lines, secret)
    cat = category_lines(lp, category)
    full = cat[cat["discount_total"].fillna(0) <= 0]
    total = _effect(lp, pop, since, as_of, pre_start)
    category_eff = _effect(cat, pop, since, as_of, pre_start)
    full_price = _effect(full, pop, since, as_of, pre_start)
    verdict = _verdict(total["ci"])
    return {"category": category, "since": str(since.date()), "as_of": str(as_of.date()),
            "days": int((as_of - since).days), "n_production": int((~pop["holdout"]).sum()),
            "n_holdout": int(pop["holdout"].sum()), "total": total, "category_effect": category_eff,
            "full_price_category": full_price, "verdict": verdict,
            "waiting_for_discount": bool(full_price["ci"][1] < 0)}


def merged_population(policies: list[dict]) -> pd.DataFrame:
    return _population(pd.concat([p["population"] for p in policies], ignore_index=True))


def portfolio(lines: pd.DataFrame, policies: list[dict], as_of, secret: bytes) -> dict:
    as_of = pd.Timestamp(as_of)
    since = min(pd.Timestamp(p["since"]) for p in policies)
    pop = merged_population(policies)
    total = _effect(_pseudonymous_lines(lines, secret), pop, since, as_of, since - (as_of - since))
    n = int((~pop["holdout"]).sum())
    rows = [{k: p.get(k) for k in ("category", "experiment_id", "since", "status", "ended", "reason")}
            | {"n_members": int(_population(p["population"]).shape[0]), "last": (p.get("holdout_results") or [None])[-1]}
            for p in policies]
    return {"as_of": str(as_of.date()), "since": str(since.date()), "days": int((as_of - since).days),
            "n_production": n, "n_holdout": int(pop["holdout"].sum()), "n_policies": len(policies),
            "per_member": total, "verdict": _verdict(total["ci"]),
            "incremental_total": {"est": total["est"] * n, "ci": [total["ci"][0] * n, total["ci"][1] * n]},
            "policies": rows}


def portfolio_lines(r: dict) -> list[str]:
    t, inc = r["per_member"], r["incremental_total"]
    verdict = {"POSITIVE": "menambah kontribusi bersih", "NEGATIVE": "mengurangi kontribusi bersih",
               "INCONCLUSIVE": "belum terbukti berbeda dari holdout"}[r["verdict"]]
    lines = [f"- Periode {r['since']} s.d. {r['as_of']} ({r['days']} hari), {r['n_policies']} kebijakan: "
             f"{r['n_production']:,} member produksi vs {r['n_holdout']:,} member global holdout.",
             f"- Kontribusi bersih tambahan per member: {_rp(t['est'])} (CI 95% {_rp(t['ci'][0])} s.d. {_rp(t['ci'][1])}). "
             f"Personalisasi secara keseluruhan {verdict}.",
             f"- Nilai tambah total: {_rp(inc['est'])}; untuk business case dipakai batas bawah {_rp(inc['ci'][0])}.",
             "", "| Kebijakan | Status | Sejak | Member | Evaluasi terakhir |", "|---|---|---|---|---|"]
    for p in r["policies"]:
        last = p["last"]
        ev = f"{last['verdict']} {_rp(last['est'])} per member ({last['as_of']})" if last else "belum dievaluasi"
        lines.append(f"| {p['category']} | {p['status']} | {p['since']} | {p['n_members']:,} | {ev} |")
    return lines


def due(p: dict, as_of, every: int = EVAL_EVERY_DAYS) -> bool:
    as_of = pd.Timestamp(as_of)
    if (as_of - pd.Timestamp(p["since"])).days < MIN_DAYS:
        return False
    last = p.get("holdout_last_eval")
    return last is None or (as_of - pd.Timestamp(last)).days >= every


def _rp(v: float) -> str:
    return f"Rp{v:,.0f}".replace(",", ".")


def summary_lines(r: dict) -> list[str]:
    t, c, f = r["total"], r["category_effect"], r["full_price_category"]
    verdict = {"POSITIVE": "menambah kontribusi bersih", "NEGATIVE": "mengurangi kontribusi bersih",
               "INCONCLUSIVE": "belum terbukti berbeda dari holdout"}[r["verdict"]]
    lines = [f"- Periode {r['since']} s.d. {r['as_of']} ({r['days']} hari): {r['n_production']:,} member produksi vs "
             f"{r['n_holdout']:,} member global holdout.",
             f"- Kontribusi bersih total per member: {_rp(t['est'])} (CI 95% {_rp(t['ci'][0])} s.d. {_rp(t['ci'][1])}). "
             f"Kebijakan {verdict}.",
             f"- Kontribusi kategori {r['category']} per member: {_rp(c['est'])} "
             f"(CI 95% {_rp(c['ci'][0])} s.d. {_rp(c['ci'][1])}).",
             f"- Pembelian kategori dengan harga penuh per member: {_rp(f['est'])} "
             f"(CI 95% {_rp(f['ci'][0])} s.d. {_rp(f['ci'][1])})."]
    if r["waiting_for_discount"]:
        lines.append("- Peringatan: penerima offer membeli lebih sedikit dengan harga penuh dibanding holdout. "
                     "Ini tanda pelanggan mulai menunggu diskon.")
    return lines
