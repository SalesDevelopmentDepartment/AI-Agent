from __future__ import annotations

import pandas as pd


def stockout_share(inventory: pd.DataFrame, test_skus: list[str], start, end) -> pd.DataFrame:
    inv = inventory[inventory["sku"].isin(test_skus)].copy()
    inv["date"] = pd.to_datetime(inv["date"])
    inv = inv[(inv["date"] >= pd.Timestamp(start)) & (inv["date"] < pd.Timestamp(end))]
    return (inv.assign(oos=inv["on_hand"] <= 0).groupby(["store_id", "sku"])["oos"].mean()
            .rename("stockout_day_share").reset_index())


def check(metrics: dict, thresholds: dict) -> list[str]:
    breaches = []
    for name, th in thresholds.items():
        if th is None or name not in metrics:
            continue
        if metrics[name] > th:
            breaches.append(f"{name}={metrics[name]:.4g} > {th}")
    return breaches
