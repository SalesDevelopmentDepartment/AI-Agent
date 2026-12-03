from __future__ import annotations

import numpy as np
import pandas as pd


def _window(lines: pd.DataFrame, as_of, lookback_days: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    return lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
                 & (lines["qty"] > 0) & lines["category"].notna()]


def complement_skus(lines: pd.DataFrame, as_of, anchor: str, comp: str, lookback_days: int = 365, n: int = 3,
                    min_baskets: int = 10) -> pd.DataFrame:
    w = _window(lines, as_of, lookback_days)
    total = w["txn_id"].nunique()
    with_anchor = set(w.loc[w["category"] == anchor, "txn_id"])
    c = w[w["category"] == comp][["txn_id", "sku"]].drop_duplicates()
    cols = ["sku", "baskets_with_anchor", "lift"]
    if not with_anchor or c.empty or total == 0:
        return pd.DataFrame(columns=cols)
    all_b = c.groupby("sku").size()
    joint = c[c["txn_id"].isin(with_anchor)].groupby("sku").size().reindex(all_b.index, fill_value=0)
    lift = (joint / len(with_anchor)) / (all_b / total)
    out = pd.DataFrame({"sku": all_b.index.astype(str), "baskets_with_anchor": joint.to_numpy(), "lift": lift.to_numpy()})
    out = out[out["baskets_with_anchor"] >= min_baskets]
    return out.sort_values(["lift", "baskets_with_anchor"], ascending=False).head(n).reset_index(drop=True)


def routine_sku(lines: pd.DataFrame, as_of, category: str, account_ids, lookback_days: int = 365) -> pd.Series:
    w = _window(lines, as_of, lookback_days)
    w = w[(w["category"] == category) & w["account_id"].isin(set(account_ids))]
    if w.empty:
        return pd.Series(dtype=object)
    d = w.groupby(["account_id", "sku"])["ts"].apply(lambda s: s.dt.normalize().nunique()).rename("days").reset_index()
    d = d.sort_values(["account_id", "days", "sku"], ascending=[True, False, True]).drop_duplicates("account_id")
    return d.set_index("account_id")["sku"].astype(str)


def in_stock(account_ids: pd.Series, skus: pd.Series, accounts: pd.DataFrame, store_sku: pd.DataFrame) -> pd.Series:
    home = accounts.set_index(accounts["account_id"].astype(str))["home_store_id"].astype(str)
    carried = set(zip(store_sku["store_id"].astype(str), store_sku["sku"].astype(str)))
    st = account_ids.astype(str).map(home)
    return pd.Series([(s, k) in carried if isinstance(k, str) else False for s, k in zip(st, skus)], index=account_ids.index)


def brand_hint(lines: pd.DataFrame, products: pd.DataFrame, as_of, category: str, account_ids,
               lookback_days: int = 365) -> pd.Series:
    if products is None or "brand" not in products.columns:
        return pd.Series(dtype=object)
    brand = products.set_index(products["sku"].astype(str))["brand"]
    w = _window(lines, as_of, lookback_days)
    w = w.assign(brand=w["sku"].astype(str).map(brand)).dropna(subset=["brand"])
    target = w[w["category"] == category]
    if target.empty:
        return pd.Series(dtype=object)
    popular = target.groupby("brand")["account_id"].nunique().sort_values(ascending=False)
    avail = set(products.loc[products["category"] == category, "brand"].dropna())
    mine = w[w["account_id"].isin(set(account_ids)) & w["brand"].isin(avail) & (w["category"] != category)]
    best = (mine.groupby(["account_id", "brand"])["net_sales"].sum().reset_index()
            .sort_values(["account_id", "net_sales"], ascending=[True, False]).drop_duplicates("account_id")
            .set_index("account_id")["brand"])
    ids = pd.Index(list(account_ids))
    return pd.Series(best.reindex(ids).fillna(popular.index[0]).to_numpy(), index=ids)


def bundle_pair(lines: pd.DataFrame, as_of, anchor: str, comp: str, discount_pct: float,
                lookback_days: int = 365) -> dict | None:
    w = _window(lines, as_of, lookback_days)
    a = w[w["category"] == anchor][["txn_id", "sku"]].drop_duplicates()
    b = w[w["category"] == comp][["txn_id", "sku"]].drop_duplicates()
    pair = a.merge(b, on="txn_id", suffixes=("_a", "_b"))
    if pair.empty:
        return None
    top = pair.groupby(["sku_a", "sku_b"]).size().idxmax()
    price = (w.assign(unit=w["net_sales"] / w["qty"]).groupby("sku")["unit"].median())
    pa, pb = float(price.get(top[0], np.nan)), float(price.get(top[1], np.nan))
    if not (np.isfinite(pa) and np.isfinite(pb)):
        return None
    return {"bundle_skus": f"{top[0]}+{top[1]}", "bundle_price": round(pa + pb * (1 - discount_pct / 100), 0),
            "bundle_regular_price": round(pa + pb, 0)}
