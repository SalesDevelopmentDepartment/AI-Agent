from __future__ import annotations

import math

import pandas as pd

ONE_SIDED_Z95 = 1.6449
MIN_STOCKOUT_DAYS = 3


def _window(df: pd.DataFrame, start, end) -> pd.DataFrame:
    d = df.copy()
    d["date"] = pd.to_datetime(d["date"])
    return d[(d["date"] >= pd.Timestamp(start)) & (d["date"] < pd.Timestamp(end))]


def stockout_share(inventory: pd.DataFrame, test_skus: list[str], start, end) -> pd.DataFrame:
    inv = _window(inventory[inventory["sku"].isin(test_skus)], start, end)
    return (inv.assign(oos=inv["on_hand"] <= 0).groupby(["store_id", "sku"])["oos"].mean()
            .rename("stockout_day_share").reset_index())


def ranged_pairs(inventory: pd.DataFrame) -> pd.DataFrame:
    return inventory.loc[inventory["on_hand"] > 0, ["store_id", "sku"]].drop_duplicates()


def store_stockout(inventory: pd.DataFrame, test_skus: list[str], start, end) -> pd.DataFrame:
    test = inventory[inventory["sku"].isin(test_skus)]
    inv = _window(test, start, end).merge(ranged_pairs(test), on=["store_id", "sku"])
    if inv.empty:
        return pd.DataFrame(columns=["store_id", "stockout_day_share", "sku_days"])
    g = inv.assign(oos=inv["on_hand"] <= 0).groupby("store_id")["oos"]
    return pd.DataFrame({"stockout_day_share": g.mean(), "sku_days": g.size()}).reset_index()


def daily_store_share(inventory: pd.DataFrame, test_skus: list[str], start, end) -> pd.DataFrame:
    test = inventory[inventory["sku"].isin(test_skus)]
    inv = _window(test, start, end).merge(ranged_pairs(test), on=["store_id", "sku"])
    if inv.empty:
        return pd.DataFrame(columns=["store_id", "date", "share"])
    return (inv.assign(oos=inv["on_hand"] <= 0).groupby(["store_id", "date"])["oos"].mean()
            .rename("share").reset_index())


def store_stockout_change(inventory: pd.DataFrame, test_skus: list[str], baseline_start, start, end) -> pd.DataFrame:
    during = store_stockout(inventory, test_skus, start, end)
    base = store_stockout(inventory, test_skus, baseline_start, start).rename(
        columns={"stockout_day_share": "baseline_share", "sku_days": "baseline_sku_days"})
    out = during.merge(base, on="store_id", how="left")
    out["baseline_share"] = out["baseline_share"].fillna(0.0)
    out["increase"] = out["stockout_day_share"] - out["baseline_share"]
    db = daily_store_share(inventory, test_skus, baseline_start, start).groupby("store_id")["share"]
    dd = daily_store_share(inventory, test_skus, start, end).groupby("store_id")["share"]
    n0 = out["store_id"].map(db.size()).fillna(0)
    n1 = out["store_id"].map(dd.size()).fillna(0)
    sd = out["store_id"].map(db.std(ddof=1)).fillna(0.0)
    se = sd * ((1 / n0.where(n0 > 0)) + (1 / n1.where(n1 > 0))) ** 0.5
    out["days"] = n1.astype(int)
    out["se"] = se.fillna(0.0)
    out["increase_lower95"] = out["increase"] - ONE_SIDED_Z95 * out["se"]
    return out


def stockout_harmful(per_store: pd.DataFrame, limit: float | None) -> pd.Series:
    if limit is None or per_store.empty:
        return pd.Series(False, index=per_store.index)
    return ((per_store["increase"] > limit) & (per_store["increase_lower95"] > 0)
            & (per_store["days"] >= MIN_STOCKOUT_DAYS))


def rate_diff(assignment: pd.DataFrame, events: pd.DataFrame, kind: str, start, end) -> dict | None:
    if assignment.empty:
        return None
    ev = _window(events[events["kind"] == kind], start, end)
    hit = assignment["account_id"].astype(str).isin(set(ev["account_id"].astype(str)))
    z = assignment["z_offer"] == 1
    n_t, n_c = int(z.sum()), int((~z).sum())
    if not n_t or not n_c:
        return None
    rt, rc = float(hit[z].mean()), float(hit[~z].mean())
    pooled = float(hit.mean())
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_t + 1 / n_c))
    return {"treated_rate": rt, "control_rate": rc, "diff": rt - rc, "lower": rt - rc - ONE_SIDED_Z95 * se,
            "n_treated": n_t, "n_control": n_c}


def harmful(r: dict | None, threshold: float | None) -> bool:
    return bool(r) and threshold is not None and r["diff"] > threshold and r["lower"] > 0
