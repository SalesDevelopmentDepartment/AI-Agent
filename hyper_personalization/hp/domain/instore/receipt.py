from __future__ import annotations

import pandas as pd


def _name(category) -> str:
    return str(category or "").replace("_", " ").split("-", 1)[-1].strip().lower() or "belanja"


def message(row: pd.Series) -> str:
    cat = "semua kategori" if row.get("category") == "semua_kategori" else _name(row.get("category"))
    until = pd.Timestamp(row["valid_to"]).strftime("%d/%m")
    pct = float(row.get("discount_pct") or 0)
    if row.get("benefit") == "points":
        return f"Dapatkan poin {pct:g}% untuk belanja {cat} Anda sampai {until}."
    if pct == 0:
        return f"Waktunya belanja {cat} lagi? Stok favorit Anda tersedia di toko."
    if pd.notna(row.get("bundle_with")) and row.get("bundle_with"):
        return f"Diskon {pct:g}% {cat} bila dibeli bersama {_name(row['bundle_with'])}, berlaku sampai {until}."
    if pd.notna(row.get("max_discount_rp")) and row.get("max_discount_rp"):
        return f"Voucher {pct:g}% untuk belanja {cat}, potongan maksimal Rp{float(row['max_discount_rp']):,.0f}, sampai {until}."
    return f"Voucher {pct:g}% untuk {cat} menunggu Anda, berlaku sampai {until}."
