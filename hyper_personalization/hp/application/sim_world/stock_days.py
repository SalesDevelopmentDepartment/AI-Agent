from __future__ import annotations

import pandas as pd

HISTORY = "stockout_history"
COLS = ["store_id", "sku"]


def ranged(ds: dict) -> pd.DataFrame:
    parts = [ds["store_sku"][COLS]]
    for k in ("stockout", HISTORY):
        if ds.get(k) is not None and len(ds[k]):
            parts.append(ds[k][COLS])
    return pd.concat(parts, ignore_index=True).astype(str).drop_duplicates().reset_index(drop=True)


def latest(ds: dict) -> tuple[pd.Timestamp | None, pd.DataFrame | None]:
    """Snapshot stok kosong nyata terbaru: riwayat per tanggal atau snapshot yang dimuat bersama dataset."""
    snaps = []
    hist = ds.get(HISTORY)
    if hist is not None and len(hist):
        d = pd.Timestamp(hist["date"].max()).normalize()
        snaps.append((d, hist.loc[hist["date"] == d, COLS]))
    if ds.get("stockout") is not None and ds.get("stock_date") is not None:
        snaps.append((pd.Timestamp(ds["stock_date"]).normalize(), ds["stockout"][COLS]))
    return max(snaps, key=lambda s: s[0]) if snaps else (None, None)


def for_day(ds: dict, day, all_pairs: pd.DataFrame | None) -> dict:
    hist = ds.get(HISTORY)
    if hist is None or all_pairs is None:
        return ds
    day = pd.Timestamp(day).normalize()
    base = {k: v for k, v in ds.items() if k not in ("stockout", "stock_date", "stock_source_date")}
    out, source = hist.loc[hist["date"] == day, COLS].astype(str), day
    if out.empty:
        last, snap = latest(ds)
        if last is None or day <= last:
            return base
        out, source = snap.astype(str), last
    gone = pd.MultiIndex.from_frame(out)
    keep = ~pd.MultiIndex.from_frame(all_pairs).isin(gone)
    return {**base, "stockout": out.reset_index(drop=True), "stock_date": day, "stock_source_date": source,
            "store_sku": all_pairs[keep].reset_index(drop=True)}
