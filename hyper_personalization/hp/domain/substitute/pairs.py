from __future__ import annotations

import numpy as np
import pandas as pd


def _window(lines: pd.DataFrame, as_of, lookback_days: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    return lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
                 & lines["account_id"].notna() & (lines["qty"] > 0) & lines["sku"].notna() & lines["category"].notna()]


def _pair_counts(df: pd.DataFrame, key: str) -> pd.Series:
    m = df.merge(df, on=key, suffixes=("", "_b"))
    m = m[m["sku"] != m["sku_b"]]
    return m.groupby(["sku", "sku_b"]).size()


def substitute_pairs(lines: pd.DataFrame, as_of, lookback_days: int = 365, max_skus: int = 200,
                     min_both: int = 5, max_skus_per_member: int = 20) -> pd.DataFrame:
    w = _window(lines, as_of, lookback_days)
    cols = ["category", "sku", "substitute", "score", "members_both", "same_basket"]
    out = []
    for cat, g in w.groupby("category"):
        top = g.groupby("sku")["account_id"].nunique().sort_values(ascending=False).head(max_skus)
        if len(top) < 2:
            continue
        g = g[g["sku"].isin(top.index)]
        ms = g.groupby(["account_id", "sku"])["date"].nunique().rename("days").reset_index()
        ms = ms.sort_values(["account_id", "days"], ascending=[True, False]).groupby("account_id").head(max_skus_per_member)
        both = _pair_counts(ms[["account_id", "sku"]], "account_id")
        if both.empty:
            continue
        same = _pair_counts(g[["txn_id", "sku"]].drop_duplicates(), "txn_id").reindex(both.index, fill_value=0)
        n = ms.groupby("sku").size()
        a = both.index.get_level_values(0)
        b = both.index.get_level_values(1)
        denom = np.sqrt(n.reindex(a).to_numpy(float) * n.reindex(b).to_numpy(float)).clip(min=1.0)
        score = both.to_numpy(float) / denom * np.clip(1.0 - same.to_numpy(float) / both.to_numpy(float), 0.0, 1.0)
        f = pd.DataFrame({"category": cat, "sku": a, "substitute": b, "score": score,
                          "members_both": both.to_numpy(), "same_basket": same.to_numpy()})
        out.append(f[(f["members_both"] >= min_both) & (f["score"] > 0)])
    if not out:
        return pd.DataFrame(columns=cols)
    return pd.concat(out, ignore_index=True).sort_values(["sku", "score"], ascending=[True, False])[cols]


def brand_boost(pairs: pd.DataFrame, products: pd.DataFrame | None, boost: float) -> pd.DataFrame:
    out = pairs.copy()
    if products is None or "brand" not in products.columns or out.empty:
        out["same_brand"] = False
        return out
    brand = products.set_index(products["sku"].astype(str))["brand"]
    a, b = out["sku"].astype(str).map(brand), out["substitute"].astype(str).map(brand)
    out["same_brand"] = (a == b) & a.notna()
    out["score"] = out["score"] * np.where(out["same_brand"], 1.0 + boost, 1.0)
    return out


def favourite_skus(lines: pd.DataFrame, as_of, lookback_days: int = 180, top: int = 3) -> pd.DataFrame:
    w = _window(lines, as_of, lookback_days)
    f = w.groupby(["account_id", "sku"]).agg(category=("category", "first"), days=("date", "nunique")).reset_index()
    f = f.sort_values(["account_id", "days", "sku"], ascending=[True, False, True])
    f["rank"] = f.groupby("account_id").cumcount() + 1
    return f[f["rank"] <= top].reset_index(drop=True)


def alternatives(fav: pd.DataFrame, pairs: pd.DataFrame, k: int = 3, unavailable: set | None = None) -> pd.DataFrame:
    p = pairs if not unavailable else pairs[~pairs["substitute"].isin(unavailable)]
    p = p.sort_values(["sku", "score"], ascending=[True, False]).groupby("sku").head(k)
    m = fav.merge(p[["sku", "substitute", "score"]], on="sku", how="inner")
    m["alt_rank"] = m.groupby(["account_id", "sku"]).cumcount() + 1
    return m[["account_id", "category", "sku", "substitute", "score", "alt_rank"]].reset_index(drop=True)
