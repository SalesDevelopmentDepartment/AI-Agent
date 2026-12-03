from __future__ import annotations

import pandas as pd

COMPLEMENT = "pelengkap"
SUBSTITUTE = "substitusi"
NEUTRAL = "netral"


def _window(lines: pd.DataFrame, as_of, lookback_days: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    return lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
                 & lines["account_id"].notna() & (lines["qty"] > 0) & lines["category"].notna()]


def _lift(df: pd.DataFrame, key: str) -> pd.DataFrame:
    pairs = df.merge(df, on=key, suffixes=("_a", "_b"))
    pairs = pairs[pairs["category_a"] < pairs["category_b"]]
    n = df[key].nunique()
    single = df.groupby("category")[key].nunique()
    both = pairs.groupby(["category_a", "category_b"]).size().rename("n").reset_index()
    both["lift"] = both["n"] * n / (both["category_a"].map(single) * both["category_b"].map(single))
    return both


def category_relations(lines: pd.DataFrame, as_of, lookback_days: int = 365, complement_lift: float = 1.2,
                       substitute_ratio: float = 0.8, min_members: int = 30,
                       categories: list[str] | None = None) -> pd.DataFrame:
    w = _window(lines, as_of, lookback_days)
    if categories is not None:
        w = w[w["category"].isin(categories)]
    basket = _lift(w[["txn_id", "category"]].drop_duplicates(), "txn_id").rename(
        columns={"n": "baskets_both", "lift": "basket_lift"})
    member = _lift(w[["account_id", "category"]].drop_duplicates(), "account_id").rename(
        columns={"n": "members_both", "lift": "member_lift"})
    df = member.merge(basket, on=["category_a", "category_b"], how="left").fillna({"baskets_both": 0, "basket_lift": 0.0})
    df = df[df["members_both"] >= min_members]
    ratio = df["basket_lift"] / df["member_lift"].where(df["member_lift"] > 0)
    df["relation"] = NEUTRAL
    df.loc[df["basket_lift"] >= complement_lift, "relation"] = COMPLEMENT
    df.loc[(df["member_lift"] >= 1.0) & (ratio < substitute_ratio) & (df["basket_lift"] < 1.0), "relation"] = SUBSTITUTE
    return df.sort_values(["relation", "basket_lift"], ascending=[True, False]).reset_index(drop=True)


def member_affinity(lines: pd.DataFrame, as_of, lookback_days: int = 365, top: int = 5) -> pd.DataFrame:
    w = _window(lines, as_of, lookback_days)
    w = w[w["net_sales"] > 0]
    spend = w.groupby(["account_id", "category"])["net_sales"].sum().rename("spend").reset_index()
    spend["share"] = spend["spend"] / spend.groupby("account_id")["spend"].transform("sum")
    spend = spend.sort_values(["account_id", "share"], ascending=[True, False])
    spend["rank"] = spend.groupby("account_id").cumcount() + 1
    return spend[spend["rank"] <= top].reset_index(drop=True)
