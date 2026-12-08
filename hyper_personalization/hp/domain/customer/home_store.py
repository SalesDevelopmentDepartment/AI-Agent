from __future__ import annotations

import pandas as pd


def reassign(accounts: pd.DataFrame, lines: pd.DataFrame, inactive, as_of, days: int = 90) -> tuple[pd.DataFrame, int]:
    gone = set(map(str, inactive))
    home = accounts["home_store_id"].astype("string")
    stale = home.isin(gone).to_numpy()
    if not stale.any():
        return accounts, 0
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=days)) & lines["account_id"].notna()
              & ~lines["store_id"].astype(str).isin(gone)]
    visits = w.assign(day=w["ts"].dt.normalize()).groupby(["account_id", "store_id"])["day"].nunique().reset_index()
    best = (visits.sort_values(["account_id", "day", "store_id"], ascending=[True, False, True])
            .drop_duplicates("account_id").set_index("account_id")["store_id"].astype(str))
    ids = accounts["account_id"].astype(str)
    new = ids.map(best)
    moved = stale & new.notna().to_numpy()
    out = accounts.copy()
    out.loc[moved, "home_store_id"] = new[moved].to_numpy()
    return out, int(moved.sum())
