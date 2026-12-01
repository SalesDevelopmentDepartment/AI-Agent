from __future__ import annotations

import numpy as np
import pandas as pd

MIN_CELLS = 200
SLOPE_CAP = 8.0


def _demean(df: pd.DataFrame, col: str) -> pd.Series:
    v = df[col]
    return v - df.groupby(["store_id", "category"])[col].transform("mean") \
        - df.groupby(["week", "category"])[col].transform("mean") + df.groupby("category")[col].transform("mean")


def _slope(g: pd.DataFrame) -> tuple[float, int]:
    x, y = g["depth_dm"].to_numpy(float), g["logit_dm"].to_numpy(float)
    var = float(np.dot(x, x))
    return (float(np.dot(x, y) / var) if var > 0 else float("nan")), int(len(g))


def promo_response(lines: pd.DataFrame, as_of, lookback_days: int = 365, categories: list[str] | None = None,
                   default_slope: float = 2.0) -> dict:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["ts"] >= as_of - pd.Timedelta(days=lookback_days)) & (lines["ts"] < as_of)
              & lines["account_id"].notna() & (lines["qty"] > 0) & (lines["net_sales"] > 0)]
    w = w.assign(week=w["ts"].dt.to_period("W").dt.start_time,
                 gross=w["net_sales"] + w["discount_total"].fillna(0).clip(lower=0),
                 disc=w["discount_total"].fillna(0).clip(lower=0))
    base = w.groupby(["store_id", "week"])["account_id"].nunique().rename("active")
    cells = w.groupby(["store_id", "week", "category"]).agg(buyers=("account_id", "nunique"), gross=("gross", "sum"),
                                                            disc=("disc", "sum")).join(base, on=["store_id", "week"])
    cells = cells[cells["active"] >= 20].reset_index()
    if categories is not None:
        cells = cells[cells["category"].isin(categories)]
    rate = ((cells["buyers"] + 0.5) / (cells["active"] + 1.0)).clip(1e-4, 1 - 1e-4)
    cells = cells.assign(logit=np.log(rate / (1 - rate)), depth=cells["disc"] / cells["gross"].where(cells["gross"] > 0))
    cells = cells.dropna(subset=["depth"])
    cells = cells.assign(logit_dm=_demean(cells, "logit"), depth_dm=_demean(cells, "depth"))
    pooled, n_all = _slope(cells) if len(cells) else (float("nan"), 0)
    pooled = default_slope if not np.isfinite(pooled) or n_all < MIN_CELLS else float(np.clip(pooled, 0.0, SLOPE_CAP))
    per = {}
    for c, g in cells.groupby("category"):
        s, n = _slope(g)
        weight = n / (n + MIN_CELLS)
        own = float(np.clip(s, 0.0, SLOPE_CAP)) if np.isfinite(s) else pooled
        per[str(c)] = {"slope": weight * own + (1 - weight) * pooled, "raw_slope": s if np.isfinite(s) else None,
                       "cells": n, "promo_cell_share": float((g["depth"] >= 0.05).mean()),
                       "avg_depth": float(g["depth"].mean())}
    return {"as_of": str(as_of.date()), "lookback_days": lookback_days, "pooled_slope": pooled,
            "pooled_cells": n_all, "pooled_from_default": bool(n_all < MIN_CELLS), "categories": per,
            "method": "log-odds pembelian kategori per toko-minggu terhadap kedalaman diskon promo, "
                      "dikoreksi efek toko-kategori dan minggu-kategori"}


def slope_for(calibration: dict, category: str) -> float:
    c = calibration.get("categories", {}).get(category)
    return float(c["slope"]) if c else float(calibration["pooled_slope"])
