from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.customer.features import account_features
from hp.domain.customer.segmentation import rfm_segments


def category_changes(lines: pd.DataFrame, as_of, recent_weeks: int = 4, base_weeks: int = 12,
                     z_alert: float = 3.0, key: str = "category") -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    end = (as_of - pd.Timedelta(days=as_of.day_of_week)).normalize()
    rec0 = end - pd.Timedelta(weeks=recent_weeks)
    base0 = rec0 - pd.Timedelta(weeks=base_weeks)
    w = lines[(lines["ts"] >= base0) & (lines["ts"] < end) & lines["account_id"].notna() & (lines["qty"] > 0)]
    w = w.assign(week=w["ts"].dt.to_period("W").dt.start_time)
    active = w.groupby("week")["account_id"].nunique()
    w = w.dropna(subset=[key])
    wk = w.groupby([key, "week"]).agg(buyers=("account_id", "nunique"), sales=("net_sales", "sum")).reset_index()
    wk["penetration"] = wk["buyers"] / wk["week"].map(active)
    wk["spend_per_buyer"] = wk["sales"] / wk["buyers"]
    wk["recent"] = wk["week"] >= rec0
    rows = []
    for cat, g in wk.groupby(key):
        r, b = g[g["recent"]], g[~g["recent"]]
        if len(r) < 2 or len(b) < 2:
            continue
        diff = r["penetration"].mean() - b["penetration"].mean()
        se = np.sqrt(r["penetration"].var(ddof=1) / len(r) + b["penetration"].var(ddof=1) / len(b))
        rows.append({key: cat, "penetration_recent": r["penetration"].mean(),
                     "penetration_base": b["penetration"].mean(), "penetration_change": diff,
                     "spend_per_buyer_recent": r["spend_per_buyer"].mean(),
                     "spend_per_buyer_base": b["spend_per_buyer"].mean(),
                     "z": float(diff / se) if se > 0 else 0.0})
    if not rows:
        return pd.DataFrame()
    out = pd.DataFrame(rows)
    out["alert"] = out["z"].abs() >= z_alert
    return out.sort_values("z", key=lambda s: -s.abs()).reset_index(drop=True)


def division_changes(lines: pd.DataFrame, products: pd.DataFrame | None, as_of, z_alert: float = 3.0) -> pd.DataFrame:
    if products is None or "division" not in products.columns:
        return pd.DataFrame()
    div = products.set_index(products["sku"].astype(str))["division"]
    return category_changes(lines.assign(division=lines["sku"].astype(str).map(div)), as_of, z_alert=z_alert,
                            key="division")


def segment_breakdown(lines: pd.DataFrame, as_of, categories: list[str], segment_of: pd.Series,
                      z_alert: float = 3.0) -> pd.DataFrame:
    if not categories:
        return pd.DataFrame()
    seg = lines["account_id"].astype(str).map(segment_of)
    parts = []
    for s in sorted(seg.dropna().unique()):
        ch = category_changes(lines[seg == s], as_of, z_alert=z_alert)
        if len(ch):
            parts.append(ch[ch["category"].isin(categories)].assign(segment=s))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def store_patterns(lines: pd.DataFrame, accounts: pd.DataFrame, as_of, lookback_days: int = 180,
                   min_members: int = 50, top: int = 3) -> tuple[pd.DataFrame, pd.DataFrame]:
    as_of = pd.Timestamp(as_of)
    home = accounts.assign(account_id=accounts["account_id"].astype(str)).set_index("account_id")["home_store_id"].astype(str)
    w = lines[(lines["ts"] >= as_of - pd.Timedelta(days=lookback_days)) & (lines["ts"] < as_of)
              & lines["account_id"].notna() & (lines["qty"] > 0)]
    w = w.assign(home=w["account_id"].astype(str).map(home)).dropna(subset=["home"])
    members = w.groupby("home")["account_id"].nunique()
    stores = members[members >= min_members].index
    pen = (w.groupby(["home", "category"])["account_id"].nunique().unstack(fill_value=0)
           .div(members, axis=0).loc[stores])
    chain = w.groupby("category")["account_id"].nunique() / w["account_id"].nunique()
    idx = pen.div(chain, axis=1)
    opp = (idx.stack().rename("index").reset_index().rename(columns={"home": "store_id"})
           .merge(chain.rename("chain_penetration"), left_on="category", right_index=True))
    opp["store_penetration"] = opp.apply(lambda r: pen.loc[r["store_id"], r["category"]], axis=1)
    opp = opp[opp["chain_penetration"] >= 0.05].sort_values(["store_id", "index"])
    opp = opp.groupby("store_id").head(top).reset_index(drop=True)
    seg = rfm_segments(account_features(lines, as_of)).assign(account_id=lambda d: d["account_id"].astype(str))
    seg["store_id"] = seg["account_id"].map(home)
    mix = (seg.dropna(subset=["store_id"]).groupby(["store_id", "segment"]).size().unstack(fill_value=0))
    mix = mix.div(mix.sum(axis=1), axis=0).loc[mix.index.intersection(stores)].reset_index()
    return opp, mix
