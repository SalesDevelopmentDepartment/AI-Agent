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


def for_day(ds: dict, day, all_pairs: pd.DataFrame | None) -> dict:
    hist = ds.get(HISTORY)
    if hist is None or all_pairs is None:
        return ds
    base = {k: v for k, v in ds.items() if k not in ("stockout", "stock_date")}
    out = hist.loc[hist["date"] == pd.Timestamp(day).normalize(), COLS].astype(str)
    if out.empty:
        return base
    gone = pd.MultiIndex.from_frame(out)
    keep = ~pd.MultiIndex.from_frame(all_pairs).isin(gone)
    return {**base, "stockout": out.reset_index(drop=True), "stock_date": pd.Timestamp(day).normalize(),
            "store_sku": all_pairs[keep].reset_index(drop=True)}
