from __future__ import annotations

from hp.domain.simulation.truth import PROGRAMS
from hp.domain.targeting import new_product, sku_personal

DECISIONS = {"SCALE_UP_CONTROLLED": "diperbesar bertahap", "STOP_EARLY_EFFICACY": "terbukti efektif lebih awal",
             "STOP_NEGLIGIBLE": "dihentikan karena efeknya terlalu kecil",
             "STOP_NEGATIVE": "dihentikan karena merugikan",
             "STOP_IMMATERIAL": "terbukti untung tetapi uangnya di bawah batas layak, tidak diperluas", "STOP_EARLY_HARM": "dihentikan lebih awal karena merugikan",
             "CONTINUE_TO_NEXT_STAGE": "dilanjutkan ke tahap 2", "CONTINUE": "dilanjutkan",
             "UNDERPOWERED": "data belum cukup untuk memutuskan"}
VERDICTS = {"INCONCLUSIVE": "belum dapat disimpulkan", "POSITIVE": "masih menguntungkan", "NEGATIVE": "merugikan",
            "CONFIRMED": "masih menguntungkan", "HARMFUL": "merugikan"}
TONES = {"SCALE_UP_CONTROLLED": "good", "STOP_EARLY_EFFICACY": "good", "STOP_NEGLIGIBLE": "warn",
         "STOP_NEGATIVE": "bad", "STOP_EARLY_HARM": "bad", "STOP_IMMATERIAL": "warn"}


def _rp(v) -> str:
    return f"Rp{float(v):,.0f}".replace(",", ".")


def _cat(h: dict) -> str:
    if sku_personal.is_pooled(h.get("category")):
        return sku_personal.LABEL
    if new_product.is_pooled(h.get("category")):
        return new_product.LABEL
    return str(h.get("category") or h.get("experiment_id") or "").replace("_", " ")


def text(h: dict) -> tuple[str, str] | None:
    e = h.get("event")
    if e == "LAUNCH":
        disc = f" diskon {h['discount_pct']}%" if h.get("discount_pct") else ""
        return f"Meluncurkan uji {_cat(h)}{disc} ke {int(h.get('n_accounts') or 0):,} member".replace(",", "."), "info"
    if e == "LAUNCH_COHORT2":
        return f"Mengirim gelombang kedua {h.get('experiment_id')}", "info"
    if e in ("EVALUATE_STAGE1", "EVALUATE_STAGE2"):
        stage = e[-1]
        label = DECISIONS.get(h.get("decision"), h.get("decision") or "")
        return (f"Evaluasi tahap {stage} {h.get('experiment_id')}: efek bersih {_rp(h.get('theta_H_net') or 0)} "
                f"per member prioritas, {label}"), TONES.get(h.get("decision"), "info")
    if e == "LADDER_VOUCHER":
        return (f"Voucher langkah 2 {h.get('experiment_id')} cohort {h.get('cohort')}: {int(h.get('vouchers') or 0):,} member "
                f"belum kembali, {int(h.get('returned') or 0):,} sudah kembali setelah pesan").replace(",", "."), "info"
    if e == "PROJECTION":
        return (f"Proyeksi bila {h.get('experiment_id')} diteruskan setahun: margin bersih {_rp(h.get('conservative_rp') or 0)} "
                f"(hati-hati) s.d. {_rp(h.get('estimate_rp') or 0)} (taksiran)"), "info"
    if e == "DECISION":
        return f"Keputusan {h.get('experiment_id')}: {DECISIONS.get(h.get('decision'), h.get('decision'))}", \
            TONES.get(h.get("decision"), "info")
    if e == "PRODUCTION_ROLLOUT":
        n = int(h.get("recipients") or 0)
        return f"Program terbukti {_cat(h)} dikirim ke {n:,} member baru".replace(",", "."), "good"
    if e == "PRODUCTION_STOP":
        return f"Program produksi {_cat(h)} dihentikan: {h.get('reason') or 'tidak lagi menguntungkan'}", "warn"
    if e in ("POSTPONE", "NO_GO"):
        reason = "; ".join(h.get("reasons") or []) or "belum ada kandidat yang dampaknya dapat dibuktikan"
        return f"Mesin menunggu: {reason}", "muted"
    if e == "HOLDOUT_EVAL":
        v = VERDICTS.get(h.get("verdict"), h.get("verdict") or "")
        return f"Cek berkala program {_cat(h)} terhadap kelompok holdout: {v}", "info"
    if e == "PORTFOLIO_EVAL":
        v = VERDICTS.get(h.get("verdict"), h.get("verdict") or "")
        return f"Evaluasi semua program produksi terhadap global holdout: {v}", "info"
    if e == "DRIFT_ALERT":
        return "Pola data member bergeser dari saat model dilatih; mesin menandai untuk dipantau", "warn"
    if e in ("GUARDRAIL_STORE_BLOCK", "PRODUCTION_STORE_BLOCK"):
        return f"Guardrail stok memblokir {len(h.get('stores') or [])} toko", "warn"
    if e == "CONTACT_CAP_BREACH":
        return "Batas kontak member terlampaui dan ditahan", "warn"
    if e and e.startswith("SUSPEND"):
        return f"Program dihentikan sementara oleh guardrail: {h.get('reason') or e}", "bad"
    return None


def events(states: dict[str, dict]) -> list[dict]:
    out = []
    for program, st in states.items():
        code = PROGRAMS.get(program, program)
        for h in (st or {}).get("history", []):
            r = text(h)
            if r:
                out.append({"date": h["date"], "program": code, "event": h["event"], "text": r[0], "tone": r[1],
                            "experiment_id": h.get("experiment_id")})
    out.sort(key=lambda x: (x["date"], x["program"]))
    return out
