from __future__ import annotations

from collections import Counter

from hp.application.sim_world import measured
from hp.domain.simulation.truth import PROGRAMS

REPORT_FILE = "management__sim_suite.md"
RESULT_FILE = "sim_suite.json"
LABELS = {
    "engines_ran": "Semua mesin berjalan sampai akhir tanpa error",
    "some_launch": "Minimal satu eksperimen diluncurkan",
    "some_scale_up": "Minimal satu kebijakan diteruskan ke produksi",
    "no_scale_up": "Tidak ada kebijakan yang diteruskan (efek sebenarnya nol atau negatif)",
    "nbo_awake": "NBO bangun (memilih aksi per segmen)",
    "nbo_not_positive": "NBO tidak memilih aksi bernilai positif",
    "avr_checked": "AVR memeriksa data stok per tanggal",
    "guardrail_hit": "Guardrail atau batas kontak terpicu",
}
STAGE = {"sleep": "tidur", "challenger": "penantang", "adopted": "aktif penuh", None: "—"}
GUARD_EVENTS = {"GUARDRAIL_STOCKOUT_SYSTEMIC", "GUARDRAIL_STORE_BLOCK", "CONTACT_CAP_BREACH", "PRODUCTION_STOP",
                "PRODUCTION_STORE_BLOCK"}


def engine_row(program: str, state: dict) -> dict:
    hist = state.get("history") or []
    events = Counter(h.get("event") for h in hist)
    decisions = Counter(h.get("decision") for h in hist if h.get("event") == "DECISION")
    reg = state.get("registry") or []
    return {"program": program, "code": PROGRAMS.get(program, program), "launches": int(events.get("LAUNCH", 0)),
            "decisions": dict(decisions), "scale_up": int(sum(v for k, v in decisions.items() if k in measured.POSITIVE)),
            "suspended": int(decisions.get("SUSPEND_GUARDRAIL", 0)), "production": len(state.get("production") or []),
            "experiments": len(reg), "status": state.get("status"),
            "guard_events": int(sum(v for k, v in events.items() if k in GUARD_EVENTS)),
            "exposure_unmonitored": int(events.get("EXPOSURE_UNMONITORED", 0))}


def wake(states: dict) -> dict:
    nbo = [s.get("nbo") or {} for s in states.values()]
    cmp_ = states.get("complement") or {}
    avr = states.get("availability") or {}
    avr_plans = [h for h in avr.get("history") or [] if h.get("event") in ("LAUNCH", "NO_GO", "PLAN")]
    lco = [((s.get("lco") or {}).get("effects") or {}) for s in states.values()]
    return {"nbo_active": any(n.get("active") for n in nbo),
            "nbo_reason": next((n.get("reason") for n in nbo if n.get("reason")), None),
            "nbo_value": next((n.get("value") for n in nbo if n.get("value")), None),
            "ppi_sku_choice": ((cmp_.get("ppi") or {}).get("sku_choice") or {}).get("stage"),
            "sow_category_choice": ((cmp_.get("sow") or {}).get("category_choice") or {}).get("stage"),
            "lco_effects": sum(len(e) for e in lco),
            "mom_available": any(((s.get("mom") or {}).get("summary") or {}).get("available") for s in states.values()),
            "avr_cycles": len(avr.get("history") or []), "avr_launches": sum(1 for h in avr_plans if h["event"] == "LAUNCH"),
            "avr_present": bool(avr)}


def summarize(name: str, label: str, states: dict, truth, roots: dict, finished: bool) -> dict:
    rows = [engine_row(p, s) for p, s in states.items()]
    acc = measured.compare(truth, roots, states) if truth is not None else {}
    return {"scenario": name, "label": label, "finished": bool(finished), "engines": rows, "wake": wake(states),
            "accuracy": acc.get("accuracy"), "coverage": acc.get("coverage"), "judged": acc.get("judged", 0),
            "launches": sum(r["launches"] for r in rows), "scale_up": sum(r["scale_up"] for r in rows),
            "suspended": sum(r["suspended"] for r in rows), "guard_events": sum(r["guard_events"] for r in rows)}


def check(key: str, s: dict) -> tuple[bool, str]:
    w = s["wake"]
    if key == "engines_ran":
        return s["finished"] and len(s["engines"]) > 0, f"{len(s['engines'])} mesin"
    if key == "some_launch":
        return s["launches"] > 0, f"{s['launches']} peluncuran"
    if key == "some_scale_up":
        return s["scale_up"] > 0, f"{s['scale_up']} diteruskan"
    if key == "no_scale_up":
        return s["scale_up"] == 0, f"{s['scale_up']} diteruskan"
    if key == "nbo_awake":
        return bool(w["nbo_active"]), w["nbo_reason"] or "-"
    if key == "nbo_not_positive":
        v = w["nbo_value"] or {}
        return not (w["nbo_active"] and float(v.get("value_policy") or 0) > 0), w["nbo_reason"] or "-"
    if key == "avr_checked":
        return w["avr_cycles"] > 0, f"{w['avr_cycles']} catatan, {w['avr_launches']} peluncuran"
    if key == "guardrail_hit":
        return s["suspended"] + s["guard_events"] > 0, f"{s['suspended']} dihentikan, {s['guard_events']} peristiwa"
    return False, "cek tidak dikenal"


def checks(s: dict, expect: list[str]) -> list[dict]:
    out = []
    for k in expect:
        ok, detail = check(k, s)
        out.append({"check": k, "label": LABELS.get(k, k), "ok": bool(ok), "detail": detail})
    return out


def _pct(v) -> str:
    return "—" if v is None else f"{v:.0%}"


def report(results: list[dict], meta: dict) -> str:
    md = ["# Suite simulasi lengkap", "",
          f"Periode {meta['start']} s.d. {meta['end']}, langkah {meta['every_days']} hari, {len(results)} skenario. "
          "Respons member disimulasikan; transaksi dasar dan stok per tanggal dari data nyata.", "",
          "| Skenario | Cek lolos | Peluncuran | Diteruskan | Dihentikan guardrail | Ketepatan keputusan | Cakupan CI |",
          "|---|---|---|---|---|---|---|"]
    for r in results:
        c = r["checks"]
        md.append(f"| {r['label']} | {sum(x['ok'] for x in c)}/{len(c)} | {r['launches']} | {r['scale_up']} | "
                  f"{r['suspended']} | {_pct(r['accuracy'])} | {_pct(r['coverage'])} |")
    for r in results:
        w = r["wake"]
        md += ["", f"## {r['label']}", ""]
        md += [f"- {'✓' if c['ok'] else '✗'} {c['label']} ({c['detail']})." for c in r["checks"]]
        md += [f"- Bagian yang bangun sendiri: NBO {'aktif' if w['nbo_active'] else 'tidur'}; pilihan SKU PPI "
               f"{STAGE.get(w['ppi_sku_choice'], w['ppi_sku_choice'])}; pilihan kategori SOW "
               f"{STAGE.get(w['sow_category_choice'], w['sow_category_choice'])}; efek per tahap LCO "
               f"{w['lco_effects']} baris; MOM {'terukur' if w['mom_available'] else 'tidur'}; AVR "
               f"{w['avr_launches']} peluncuran.", "",
               "| Mesin | Eksperimen | Peluncuran | Diteruskan | Dihentikan | Produksi | Status |",
               "|---|---|---|---|---|---|---|"]
        md += [f"| {e['code']} | {e['experiments']} | {e['launches']} | {e['scale_up']} | {e['suspended']} | "
               f"{e['production']} | {e['status'] or '—'} |" for e in r["engines"]]
    failed = [(r["label"], c["label"]) for r in results for c in r["checks"] if not c["ok"]]
    md += ["", "## Cek yang tidak lolos", ""]
    md += [f"- {a}: {b}." for a, b in failed] if failed else ["- Tidak ada."]
    return "\n".join(md) + "\n"
