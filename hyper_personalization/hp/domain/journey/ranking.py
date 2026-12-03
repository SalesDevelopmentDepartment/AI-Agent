from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.discovery import similarity

DEFAULTS = {"k": 5, "half_life_days": 60, "lookback_days": 180, "discovery_weight": 0.3}


def recent_share(lines: pd.DataFrame, as_of, half_life_days: float, lookback_days: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
              & lines["account_id"].notna() & lines["category"].notna() & (lines["net_sales"] > 0)]
    age = (as_of.normalize() - w["ts"].dt.normalize()).dt.days.to_numpy(float)
    w = w.assign(wt=w["net_sales"].to_numpy(float) * np.power(0.5, age / half_life_days))
    m = w.groupby(["account_id", "category"])["wt"].sum().unstack(fill_value=0.0)
    return m.div(m.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)


def scores(lines: pd.DataFrame, as_of, r: dict) -> pd.DataFrame:
    share = recent_share(lines, as_of, float(r["half_life_days"]), int(r["lookback_days"]))
    sim = similarity.category_similarity(share)
    disc = share @ sim
    top = disc.max(axis=1).replace(0, np.nan)
    disc = disc.div(top, axis=0).fillna(0.0) * share.max(axis=1).to_numpy()[:, None]
    return (1 - float(r["discovery_weight"])) * share + float(r["discovery_weight"]) * disc


def rank(score: pd.DataFrame, k: int) -> pd.DataFrame:
    long = score.stack().rename("score").reset_index()
    long.columns = ["account_id", "category", "score"]
    long = long[long["score"] > 0].sort_values(["account_id", "score", "category"], ascending=[True, False, True])
    long["rank"] = long.groupby("account_id").cumcount() + 1
    return long[long["rank"] <= k].reset_index(drop=True)


def popular(lines: pd.DataFrame, as_of, lookback_days: int, k: int) -> list[str]:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
              & lines["account_id"].notna() & lines["category"].notna()]
    return w.groupby("category")["account_id"].nunique().sort_values(ascending=False).head(k).index.tolist()


def ndcg(ranked: list, relevant: set, k: int) -> float:
    gains = [1.0 / np.log2(i + 2) for i, c in enumerate(ranked[:k]) if c in relevant]
    ideal = sum(1.0 / np.log2(i + 2) for i in range(min(len(relevant), k)))
    return float(sum(gains) / ideal) if ideal > 0 else float("nan")
