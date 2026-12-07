from __future__ import annotations

from hp.domain.simulation.truth import PROGRAMS
from hp.domain.targeting import new_product, sku_personal

DECISIONS = {"SCALE_UP_CONTROLLED": "Diperluas", "STOP_EARLY_EFFICACY": "Efektif",
             "STOP_NEGLIGIBLE": "Tidak signifikan", "STOP_NEGATIVE": "Merugi",
             "STOP_IMMATERIAL": "Efektif, di bawah ambang", "STOP_EARLY_HARM": "Dihentikan dini",
             "CONTINUE_TO_NEXT_STAGE": "Lanjut gelombang 2", "CONTINUE": "Lanjut",
             "UNDERPOWERED": "Data kurang", "REDESIGN_BELOW_HURDLE": "Rancang ulang",
             "SUSPEND_GUARDRAIL": "Ditangguhkan"}
VERDICTS = {"INCONCLUSIVE": "Belum konklusif", "POSITIVE": "Untung", "NEGATIVE": "Merugi",
            "CONFIRMED": "Untung", "HARMFUL": "Merugi"}
TONES = {"SCALE_UP_CONTROLLED": "good", "STOP_EARLY_EFFICACY": "good", "STOP_NEGLIGIBLE": "warn",
         "STOP_NEGATIVE": "bad", "STOP_EARLY_HARM": "bad", "STOP_IMMATERIAL": "warn"}
WAIT = (("Ramadan", "Ditunda · Ramadan"), ("sedang berjalan di produksi", "Siaga · produksi berjalan atau dihentikan"),
        ("layak diuji", "Siaga · tidak ada kandidat layak"), ("pasangan", "Siaga · tidak ada pasangan kategori"))


def _rp(v) -> str:
    v = float(v)
    return ("−" if v < 0 else "") + f"Rp{abs(v):,.0f}".replace(",", ".")


def _n(v) -> str:
    return f"{int(v or 0):,}".replace(",", ".")


def _cat(h: dict) -> str:
    if sku_personal.is_pooled(h.get("category")):
        return sku_personal.LABEL
    if new_product.is_pooled(h.get("category")):
        return new_product.LABEL
    return str(h.get("category") or h.get("experiment_id") or "").replace("_", " ")


def _wait(h: dict) -> str:
    reason = "; ".join(h.get("reasons") or [])
    for key, label in WAIT:
        if key in reason:
            return label
    return f"Siaga · {reason}" if reason else "Siaga · tidak ada kandidat layak"


def text(h: dict) -> tuple[str, str] | None:
    e = h.get("event")
    exp = h.get("experiment_id")
    if e == "LAUNCH":
        disc = f" · {h['discount_pct']}%" if h.get("discount_pct") else ""
        return f"Uji dimulai · {_cat(h)}{disc} · {_n(h.get('n_accounts'))} member", "info"
    if e == "LAUNCH_COHORT2":
        return f"Gelombang 2 dikirim · {exp}", "info"
    if e in ("EVALUATE_STAGE1", "EVALUATE_STAGE2"):
        label = DECISIONS.get(h.get("decision"), h.get("decision") or "")
        return (f"Evaluasi {e[-1]} · {exp} · {_rp(h.get('theta_H_net') or 0)}/member · {label}",
                TONES.get(h.get("decision"), "info"))
    if e == "LADDER_VOUCHER":
        return (f"Voucher langkah 2 · {exp} · {_n(h.get('vouchers'))} voucher · "
                f"{_n(h.get('returned'))} beli tanpa voucher"), "info"
    if e == "PROJECTION":
        return (f"Proyeksi 12 bulan · {exp} · {_rp(h.get('conservative_rp') or 0)} – "
                f"{_rp(h.get('estimate_rp') or 0)}"), "info"
    if e == "ML_EARLY_CHECK":
        return f"Cek awal fase {h.get('next_phase')} · {exp} · {'Lolos' if h.get('ok') else 'Gagal'}", "info"
    if e == "DECISION":
        return f"Keputusan · {exp} · {DECISIONS.get(h.get('decision'), h.get('decision'))}", \
            TONES.get(h.get("decision"), "info")
    if e == "PRODUCTION_ROLLOUT":
        return f"Rollout produksi · {_cat(h)} · {_n(h.get('recipients'))} member", "good"
    if e == "PRODUCTION_STOP":
        return f"Produksi dihentikan · {_cat(h)} · {h.get('reason') or 'tidak lagi untung'}", "warn"
    if e in ("POSTPONE", "NO_GO"):
        return _wait(h), "muted"
    if e == "HOLDOUT_EVAL":
        return f"Cek holdout · {_cat(h)} · {VERDICTS.get(h.get('verdict'), h.get('verdict') or '')}", "info"
    if e == "PORTFOLIO_EVAL":
        return f"Cek holdout portofolio · {VERDICTS.get(h.get('verdict'), h.get('verdict') or '')}", "info"
    if e == "DRIFT_ALERT":
        return "Drift data terdeteksi", "warn"
    if e in ("GUARDRAIL_STORE_BLOCK", "PRODUCTION_STORE_BLOCK"):
        return f"Guardrail stok · {len(h.get('stores') or [])} toko diblokir", "warn"
    if e == "CONTACT_CAP_BREACH":
        return "Batas kontak tercapai", "warn"
    if e and e.startswith("SUSPEND"):
        return f"Ditangguhkan guardrail · {h.get('reason') or e}", "bad"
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
