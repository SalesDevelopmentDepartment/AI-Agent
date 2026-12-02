from __future__ import annotations

import numpy as np
import pandas as pd


def _hist(lines: pd.DataFrame, as_of) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    return lines[(lines["ts"] < as_of) & lines["account_id"].notna()]


def trips_table(lines: pd.DataFrame) -> pd.DataFrame:
    return (lines.groupby("txn_id")
            .agg(account_id=("account_id", "first"), ts=("ts", "min"),
                 sales=("net_sales", "sum"), contribution=("contribution", "sum"))
            .reset_index())


def account_features(lines: pd.DataFrame, as_of) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    trips = trips_table(_hist(lines, as_of))
    g = trips.groupby("account_id")
    feats = pd.DataFrame({
        "recency_days": (as_of - g["ts"].max()).dt.days,
        "tenure_days": (as_of - g["ts"].min()).dt.days,
    })
    for w in (90, 365):
        sub = trips[trips["ts"] >= as_of - pd.Timedelta(days=w)].groupby("account_id")
        feats[f"trips_{w}"] = sub.size()
        feats[f"sales_{w}"] = sub["sales"].sum()
        feats[f"contribution_{w}"] = sub["contribution"].sum()
    cols = [c for c in feats.columns if c.startswith(("trips_", "sales_", "contribution_"))]
    feats[cols] = feats[cols].fillna(0.0)
    feats["avg_basket_365"] = feats["sales_365"] / feats["trips_365"].replace(0, np.nan)
    feats.index.name = "account_id"
    return feats.reset_index()


def category_features(lines: pd.DataFrame, as_of, category: str | None, shrink_k: float = 3.0,
                      affinity_lookback_days: int = 365) -> tuple[pd.DataFrame, float]:
    as_of = pd.Timestamp(as_of)
    hist = _hist(lines, as_of)
    recent = hist[hist["ts"] >= as_of - pd.Timedelta(days=affinity_lookback_days)]
    total = recent.groupby("account_id")["net_sales"].sum().clip(lower=0)
    cat = hist if category is None else hist[hist["category"] == category]
    cat_recent = recent if category is None else recent[recent["category"] == category]

    d = cat[["account_id", "date"]].drop_duplicates().sort_values(["account_id", "date"])
    d["gap"] = d.groupby("account_id")["date"].diff().dt.days
    ind = d.groupby("account_id")["gap"].agg(["median", "count"])
    eligible_prior = ind.loc[ind["count"] >= 2, "median"]
    prior = float(eligible_prior.median()) if len(eligible_prior) else float(d["gap"].median() if d["gap"].notna().any() else 14.0)

    out = pd.DataFrame(index=pd.Index(hist["account_id"].unique(), name="account_id"))
    spend = cat_recent.groupby("account_id")["net_sales"].sum().clip(lower=0)
    out["affinity"] = (spend / total).reindex(out.index).fillna(0.0).clip(0, 1)
    out["n_cat_purchase_days"] = d.groupby("account_id").size().reindex(out.index).fillna(0).astype(int)
    m = ind["count"].reindex(out.index).fillna(0.0)
    med = ind["median"].reindex(out.index).fillna(prior)
    out["interval_shrunk"] = (m * med + shrink_k * prior) / (m + shrink_k)
    last = d.groupby("account_id")["date"].max().reindex(out.index)
    out["days_since_last_cat"] = (as_of.normalize() - last).dt.days
    out["overdue_ratio"] = out["days_since_last_cat"] / out["interval_shrunk"]
    return out.reset_index(), prior
