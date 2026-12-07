from __future__ import annotations

import pandas as pd

from hp.application import ppi_service
from hp.application.engine.context import EngineContext

MODELS = (("propensity", "Model peluang"), ("risk", "Model risiko menjauh"), ("uplift_validation", "Model uplift"))


def record(ctx: EngineContext, ds: dict, lines: pd.DataFrame, as_of) -> None:
    p = ppi_service.rules(ctx.gov)
    if not p["enabled"] or ds.get("products") is None:
        return
    on, cover = ppi_service.pack_on(lines, ds["products"], as_of, p)
    ctx.state.setdefault("ppi", {})["pack"] = {"awake": bool(on), "coverage": round(float(cover), 4),
                                               "min": float(p["pack_min_coverage"]), "checked": str(pd.Timestamp(as_of).date())}


def models(ml: dict | None) -> list[dict]:
    out = []
    for k, name in MODELS:
        i = ((ml or {}).get(k) or {}).get("ppi") or {}
        if i.get("available"):
            out.append({"model": name, "used": bool(i.get("used")), "auc_without": i.get("auc_without"),
                        "auc_with": i.get("auc_with")})
    return out


def report(ctx: EngineContext, a: dict) -> list[str]:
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
