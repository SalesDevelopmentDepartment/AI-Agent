from __future__ import annotations

import pandas as pd

from hp.application import ppi_service, sow_service
from hp.application.engine.context import EngineContext

MODELS = (("propensity", "Model peluang"), ("risk", "Model risiko menjauh"), ("uplift_validation", "Model uplift"))


def record_sow(ctx: EngineContext, lines: pd.DataFrame, as_of) -> None:
    s = ppi_service.rules(ctx.gov)["sow"]
    if not s["enabled"]:
        return
    wl = sow_service.wallet(lines, as_of, s)
    st = {"awake": not wl.empty, "checked": str(pd.Timestamp(as_of).date()), "min_members": int(s["min_members"])}
    if not wl.empty:
        top = sow_service.by_category(lines, as_of, s, 5)
        st.update(members=int(len(wl.actual)), peers=int(wl.peers),
                  top=[{"category": str(r.category), "members": int(r.members)} for r in top.itertuples()])
    ctx.state.setdefault("sow", {})["features"] = st


def record(ctx: EngineContext, ds: dict, lines: pd.DataFrame, as_of) -> None:
    record_sow(ctx, lines, as_of)
    p = ppi_service.rules(ctx.gov)
    if not p["enabled"] or ds.get("products") is None:
        return
    on, cover = ppi_service.pack_on(lines, ds["products"], as_of, p)
    ctx.state.setdefault("ppi", {})["pack"] = {"awake": bool(on), "coverage": round(float(cover), 4),
                                               "min": float(p["pack_min_coverage"]), "checked": str(pd.Timestamp(as_of).date())}


def models(ml: dict | None, group: str = "ppi") -> list[dict]:
    out = []
    for k, name in MODELS:
        i = ((ml or {}).get(k) or {}).get(group) or {}
        if i.get("available"):
            out.append({"model": name, "used": bool(i.get("used")), "auc_without": i.get("auc_without"),
                        "auc_with": i.get("auc_with")})
    return out


def report(ctx: EngineContext, a: dict) -> list[str]:
    return _ppi_report(ctx, a) + _sow_report(ctx, a)


def _sow_report(ctx: EngineContext, a: dict) -> list[str]:
    if not ppi_service.rules(ctx.gov)["sow"]["enabled"]:
        return []
    out = ["", "## Celah belanja (SOW)", ""]
    f = (ctx.state.get("sow") or {}).get("features") or {}
    if f and not f.get("awake"):
        out.append(f"- Tidur: member dengan riwayat cukup kurang dari {f['min_members']:,}.")
    elif f:
        out.append(f"- {f['members']:,} member dibandingkan dengan {f['peers']} member serupa. Urutan kategori dengan "
                   "celah terbesar (untuk mengurutkan, bukan nilai rupiah yang bisa diraih):".replace(",", "."))
        out += [f"  {i}. {t['category']} ({t['members']:,} member di bawah kelompoknya)".replace(",", ".")
                for i, t in enumerate(f.get("top") or [], 1)]
    for k, name in MODELS:
        s = ppi_service.summary((a.get("ml") or {}).get(k), "sow")
        if s:
            out.append(f"- {name}: {s}.")
    return out if len(out) > 3 else []


def _ppi_report(ctx: EngineContext, a: dict) -> list[str]:
    if not ppi_service.rules(ctx.gov)["enabled"]:
        return []
    out = ["", "## Fitur preferensi (PPI)", ""]
    for k, name in MODELS:
        s = ppi_service.summary((a.get("ml") or {}).get(k))
        if s:
            out.append(f"- {name}: {s}.")
    pk = (ctx.state.get("ppi") or {}).get("pack")
    if pk:
        state = "aktif" if pk["awake"] else "tidur"
        out.append(f"- Ukuran kemasan: {state}; data berat/isi menutup {pk['coverage']:.0%} penjualan "
                   f"(syarat {pk['min']:.0%}).")
    return out if len(out) > 3 else []
