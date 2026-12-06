from __future__ import annotations

from hp.application.engine.context import EngineContext


def apply_outcome(ctx: EngineContext, code: str, a: dict, as_of) -> list[str]:
    c, d = a["category"], a["cfg"]["offer"]["discount_pct"]
    ex = ctx.state["excluded"]
    if code == "SUSPEND_GUARDRAIL":
        ex[c] = "ALL"
        return [f"App team: hentikan semua offer eksperimen {a['experiment_id']} mulai hari ini.",
                f"Kategori '{c}' dihentikan untuk promo personal karena guardrail dilanggar.",
                "Account yang sudah diacak tetap dianalisis secara ITT untuk catatan audit."]
    if code == "SCALE_UP_CONTROLLED":
        ex[c] = "ALL"
        harmful = sorted(s for s, r in (a.get("segment_results") or {}).items() if r.get("harmful"))
        ctx.state["production"].append({"category": c, "cfg": a["cfg"], "since": str(as_of.date()),
                                        "excluded_segments": harmful,
                                        "face_value_max": a["face_value_max"],
                                        "next_rollout": str(as_of.date()), "experiment_id": a["experiment_id"]})
        return [f"Policy {a['policy_version']} untuk '{c}' masuk produksi terkontrol dengan global holdout "
                f"{ctx.gov['global_holdout_share']:.0%}; paket rollout dibuat otomatis setiap "
                f"{a['cfg']['windows']['treatment_days']} hari.",
                "Business case memakai batas bawah CI, bukan estimasi titik."]
    if code == "REDESIGN_BELOW_HURDLE":
        ex.setdefault(c, [])
        if ex[c] != "ALL":
            ex[c].append(d)
        return [f"Kombinasi {c}/{d}% dikeluarkan; mesin mencoba level diskon lain atau kategori lain."]
    if code == "UNDERPOWERED":
        r = ctx.state["underpowered_retries"].get(c, 0) + 1
        ctx.state["underpowered_retries"][c] = r
        if r > ctx.gov["max_underpowered_retries"]:
            ex[c] = "ALL"
            return [f"Batas percobaan underpowered untuk '{c}' tercapai; kategori dikeluarkan."]
        return ["Eksperimen baru yang terpisah akan direncanakan (bukan perpanjangan)."]
    ex[c] = "ALL"
    if code == "STOP_IMMATERIAL":
        p = a.get("projection") or {}
        return [f"'{c}' terbukti untung tetapi proyeksi margin bersih setahun (hati-hati) "
                f"Rp{p.get('conservative_rp', 0):,.0f} di bawah batas layak manajemen; tidak diperluas.",
                "Mesin memilih kandidat lain yang uangnya lebih berarti."]
    return [f"Kategori '{c}' dihentikan untuk promo personal; mesin memilih kategori lain."]
