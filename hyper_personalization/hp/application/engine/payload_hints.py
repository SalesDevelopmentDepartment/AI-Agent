from __future__ import annotations

import pandas as pd

from hp.domain.offer import hints

DEFAULTS = {"enabled": True, "lookback_days": 365, "complement_skus": 3}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("payload_hints") or {})}


def apply(pay: pd.DataFrame, cfg: dict, ds: dict, lines: pd.DataFrame, as_of, r: dict) -> pd.DataFrame:
    if pay.empty or not r["enabled"] or cfg["offer"].get("unit") == "sku":
        return pay
    prog, cat, look = cfg.get("program") or "promotion", cfg["offer"]["category"], int(r["lookback_days"])
    out = pay.copy()
    ids = out["account_id"]
    if prog == "complement":
        skus = hints.complement_skus(lines, as_of, cfg["complement"]["anchor"], cat, look, int(r["complement_skus"]))
        out["sku_hint"] = ",".join(skus["sku"]) if len(skus) else ""
    elif prog in ("replenishment", "loyalty"):
        rs = ids.map(hints.routine_sku(lines, as_of, cat, ids, look))
        out["routine_sku"] = rs.fillna("")
        out["routine_sku_in_stock"] = hints.in_stock(ids, rs, ds["accounts"], ds["store_sku"])
    elif prog == "discovery":
        out["brand_hint"] = ids.map(hints.brand_hint(lines, ds.get("products"), as_of, cat, ids, look)).fillna("")
    elif prog == "bundle":
        b = hints.bundle_pair(lines, as_of, cfg["bundle"]["anchor"], cat, float(cfg["offer"]["discount_pct"]), look)
        for k, v in (b or {}).items():
            out[k] = v
    return out


def summary_line(pay: pd.DataFrame) -> str:
    parts = []
    if "sku_hint" in pay and len(pay) and pay["sku_hint"].iloc[0]:
        parts.append(f"SKU pelengkap yang disarankan: {pay['sku_hint'].iloc[0]}")
    if "routine_sku" in pay:
        parts.append(f"SKU rutin terisi {int((pay['routine_sku'] != '').sum()):,} member, "
                     f"{int(pay['routine_sku_in_stock'].sum()):,} tersedia di toko utamanya")
    if "brand_hint" in pay:
        parts.append(f"saran merek terisi {int((pay['brand_hint'] != '').sum()):,} member")
    if "bundle_skus" in pay and len(pay):
        parts.append(f"paket {pay['bundle_skus'].iloc[0]} seharga Rp{pay['bundle_price'].iloc[0]:,.0f} "
                     f"(normal Rp{pay['bundle_regular_price'].iloc[0]:,.0f})")
    return ("- **Petunjuk produk di payload**: " + "; ".join(parts) + ".\n") if parts else ""
