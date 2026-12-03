from __future__ import annotations

import pandas as pd


def category_pairs(lines: pd.DataFrame, as_of, categories: list[str] | None = None, lookback_days: int = 365,
                   min_support: float = 0.01, min_lift: float = 1.2) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
              & lines["account_id"].notna() & (lines["qty"] > 0) & lines["category"].notna()]
    if categories is not None:
        w = w[w["category"].isin(categories)]
    baskets = w[["txn_id", "category"]].drop_duplicates()
    n = baskets["txn_id"].nunique()
    cols = ["anchor", "complement", "support", "confidence", "lift", "anchor_baskets"]
    if n == 0:
        return pd.DataFrame(columns=cols)
    single = baskets["category"].value_counts()
    pair = baskets.merge(baskets, on="txn_id", suffixes=("_a", "_b"))
    pair = pair[pair["category_a"] != pair["category_b"]]
    both = pair.groupby(["category_a", "category_b"]).size().rename("n_ab").reset_index()
    both["support"] = both["n_ab"] / n
    both["anchor_baskets"] = both["category_a"].map(single).astype(int)
    both["confidence"] = both["n_ab"] / both["anchor_baskets"]
    both["lift"] = both["confidence"] / (both["category_b"].map(single) / n)
    out = both[(both["support"] >= min_support) & (both["lift"] >= min_lift)]
    out = out.rename(columns={"category_a": "anchor", "category_b": "complement"})
    return out.sort_values(["lift", "support"], ascending=False)[cols].reset_index(drop=True)
