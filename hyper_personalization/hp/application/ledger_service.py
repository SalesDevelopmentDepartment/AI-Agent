from __future__ import annotations

import json
from pathlib import Path

from hp.domain.ledger import value

DEFAULTS = {"finance_file": "config/finance_validation.json", "program_cost_rp_per_year": {}}
NAMES = {"promotion": "PRM", "winback": "WBK", "loyalty": "LOY", "complement": "CMP", "discovery": "DSC",
         "bundle": "BND", "supplier": "SUP", "replenishment": "PUR", "availability": "AVR"}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("ledger") or {})}


def _finance(path: str) -> list[dict]:
    p = Path(path)
    if not p.is_file():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    return data.get("validated") or [] if isinstance(data, dict) else []


def build(storages, cross: dict, gov: dict) -> dict:
    r = rules(gov)
    fin = _finance(r["finance_file"])
    costs = r.get("program_cost_rp_per_year") or {}
    prod = (cross or {}).get("engines") or {}
    rows = []
    for st in storages:
        state = st.load_state() or {}
        prog = state.get("program") or "promotion"
        ex = value.experiments(state.get("registry") or [])
        p = prod.get(prog)
        rr = value.run_rate({**p, "days": (cross.get("total") or {}).get("days")} if p else None)
        rows.append({"program": prog, "code": NAMES.get(prog, prog), "experiments": ex, "production": p,
                     "run_rate": rr, "finance_rp": value.finance(fin, prog), "cost_rp": costs.get(prog),
                     "net": value.net_value(rr, costs.get(prog))})
    total = (cross or {}).get("total") if (cross or {}).get("available") else None
    total_rr = value.run_rate(total)
    total_cost = sum(float(v) for v in costs.values()) if costs else None
    return {"engines": rows, "total": {"production": total, "run_rate": total_rr,
                                       "net": value.net_value(total_rr, total_cost),
                                       "overlap_rp": value.overlap(prod, total), "finance_rp": value.finance(fin)},
            "costs_set": bool(costs), "finance_rows": len(fin)}


def _rp(v) -> str:
    return "—" if v is None else ("-" if v < 0 else "") + f"Rp{abs(float(v)):,.0f}".replace(",", ".")


def lines(res: dict) -> list[str]:
    out = ["", "## Buku besar nilai (value ledger)", "",
           "| Mesin | Eksperimen selesai | Diteruskan | Proyeksi setahun (hati-hati) | Terukur di produksi | "
           "Run-rate tahunan | Tervalidasi Finance | Biaya program |", "|---|---|---|---|---|---|---|---|"]
    for e in res["engines"]:
        ex, p = e["experiments"], e["production"]
        proj = (ex["projection"] or {}).get("conservative_rp")
        out.append(f"| {e['code']} | {ex['done']} | {ex['scaled']} | {_rp(proj)} | "
                   f"{_rp(p['incremental_total']['est']) if p else '—'} | "
                   f"{_rp(e['run_rate']['est']) if e['run_rate'] else '—'} | {_rp(e['finance_rp'])} | {_rp(e['cost_rp'])} |")
    t = res["total"]
    if t["production"]:
        n = t["net"]
        out += ["", f"- Total terukur (global holdout, tanpa hitung ganda): {_rp(t['production']['incremental_total']['est'])}"
                    f"; run-rate tahunan {_rp(t['run_rate']['est'])} (batas bawah {_rp(t['run_rate']['ci'][0])})."]
        if t["overlap_rp"] is not None and abs(t["overlap_rp"]) > 0:
            out.append(f"- Jumlah per mesin melebihi total sebesar {_rp(t['overlap_rp'])} karena member tumpang tindih; "
                       "yang diklaim adalah total.")
        out.append(f"- Net Value Created (run-rate dikurangi biaya program): {_rp(n['est'])}, hati-hati "
                   f"{_rp(n['conservative'])}" + ("." if n["cost_set"] else "; biaya program belum ditetapkan "
                                                   "(governance ledger.program_cost_rp_per_year)."))
    else:
        out.append("- Belum ada kebijakan produksi, sehingga nilai terukur dan run-rate belum ada.")
    if not res["finance_rows"]:
        out.append("- Belum ada nilai yang divalidasi Finance (config/finance_validation.json).")
    return out
