from __future__ import annotations

import numpy as np
import pandas as pd


def share_matrix(lines: pd.DataFrame, as_of, lookback_days: int = 365) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
              & lines["account_id"].notna() & lines["category"].notna() & (lines["net_sales"] > 0)]
    spend = w.groupby(["account_id", "category"])["net_sales"].sum().unstack(fill_value=0.0)
    total = spend.sum(axis=1).replace(0, np.nan)
    return spend.div(total, axis=0).fillna(0.0)


def category_similarity(m: pd.DataFrame) -> pd.DataFrame:
    x = (m.to_numpy(float) > 0).astype(float)
    norm = np.sqrt(x.sum(axis=0))
    sim = (x.T @ x) / np.outer(norm, norm).clip(min=1e-9)
    np.fill_diagonal(sim, 0.0)
    return pd.DataFrame(sim, index=m.columns, columns=m.columns)


def scores(m: pd.DataFrame, sim: pd.DataFrame, target: str) -> pd.Series:
    if target not in sim.columns:
        return pd.Series(0.0, index=m.index)
    raw = m.drop(columns=[target], errors="ignore") @ sim.loc[m.columns.drop(target, errors="ignore"), target]
    top = float(raw.quantile(0.95)) if len(raw) else 0.0
    return (raw / top).clip(0.0, 1.0) if top > 0 else raw * 0.0
