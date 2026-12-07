from __future__ import annotations

from hp.application.engine.context import EngineContext


def _challenge(ctx: EngineContext, a: dict, old: dict, new: dict, as_of) -> list[str]:
    lo = (new.get("ci") or [None])[0]
    if old.get("est") is not None and (lo is None or lo <= float(old["est"])):
        a["champion_kept"] = True
        return [f"Penantang {a['experiment_id']} terbukti untung tetapi batas bawahnya (Rp{float(lo or 0):,.0f}/member) "
                f"tidak melebihi estimasi juara {old['experiment_id']} (Rp{float(old['est']):,.0f}/member); "
                "juara tetap berjalan di produksi."]
    ctx.state["production"].remove(old)
    ctx.state.setdefault("retired_production", []).append({**old, "retired": str(as_of.date()),
                                                            "replaced_by": a["experiment_id"]})
    e = next((x for x in ctx.state.get("registry", []) if x["experiment_id"] == old["experiment_id"]), None)
    if e is not None:
        e["status"] = "digantikan"
    ctx.state["production"].append(new)
    return [f"Penantang {a['experiment_id']} menggantikan juara {old['experiment_id']} di produksi; kebijakan lama "
            "dipensiunkan dan tetap tercatat di registri untuk audit dan rollback."]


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
        est = a.get("last_estimate") or {}
        new = {"category": c, "cfg": a["cfg"], "since": str(as_of.date()), "excluded_segments": harmful,
               "face_value_max": a["face_value_max"], "next_rollout": str(as_of.date()),
               "experiment_id": a["experiment_id"], "ml_phase": (a.get("ml") or {}).get("phase"),
               "est": est.get("est"), "ci": est.get("ci")}
        old = next((p for p in ctx.state["production"] if p.get("category") == c), None)
        if old is not None:
            return _challenge(ctx, a, old, new, as_of)
        ctx.state["production"].append(new)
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
