from __future__ import annotations

import numpy as np
import pandas as pd


TABLES = {
    "accounts": ["account_id", "household_id", "join_date", "home_store_id", "app_active",
                 "push_opt_in", "valid_device_token", "marketing_consent"],
    "products": ["sku", "category", "brand"],
    "store_sku": ["store_id", "sku"],
    "lines": ["txn_id", "ts", "store_id", "account_id", "sku", "qty", "net_sales",
              "discount_total", "supplier_funding", "cogs"],
}


BOOL_COLS = ["app_active", "push_opt_in", "valid_device_token", "marketing_consent"]


def validate_columns(name: str, df: pd.DataFrame) -> None:
    missing = [c for c in TABLES[name] if c not in df.columns]
    if missing:
        raise ValueError(f"Tabel '{name}' tidak memiliki kolom wajib: {missing}")


def prepare_lines(lines: pd.DataFrame, products: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = lines.copy()
    df["ts"] = pd.to_datetime(df["ts"])
    n_raw = len(df)
    df = df.drop_duplicates()
    info = {"n_lines_raw": n_raw, "n_duplicate_lines_removed": n_raw - len(df)}

    df = df.merge(products[["sku", "category"]], on="sku", how="left")
    info["share_lines_unknown_sku"] = float(df["category"].isna().mean())

    df["supplier_funding"] = df["supplier_funding"].fillna(0.0)
    valid = df["cogs"].notna() & (df["net_sales"] != 0)
    ratio = (df["cogs"] / df["net_sales"]).where(valid)
    sku_ratio = ratio.groupby(df["sku"]).median()
    cat_ratio = ratio.groupby(df["category"]).median()
    r = df["sku"].map(sku_ratio).fillna(df["category"].map(cat_ratio))
    df["cogs_imputed"] = df["cogs"].isna()
    df["cogs"] = df["cogs"].fillna(df["net_sales"] * r)
    info["share_sales_cogs_imputed"] = float(
        df.loc[df["cogs_imputed"], "net_sales"].abs().sum() / max(df["net_sales"].abs().sum(), 1e-9))
    info["share_lines_cogs_unresolved"] = float(df["cogs"].isna().mean())

    df["contribution"] = df["net_sales"] - df["cogs"] + df["supplier_funding"]
    df["date"] = df["ts"].dt.normalize()
    df["identified"] = df["account_id"].notna()
    return df, info


def window_mask(ts: pd.Series, start, end) -> pd.Series:
    return (ts >= pd.Timestamp(start)) & (ts < pd.Timestamp(end))


def account_window_sum(lines: pd.DataFrame, account_ids, start, end, col: str = "contribution",
                       id_col: str = "account_id") -> pd.Series:
    m = window_mask(lines["ts"], start, end) & lines[id_col].notna()
    s = lines.loc[m].groupby(id_col)[col].sum()
    ids = pd.Index(pd.unique(np.asarray(account_ids)))
    return s.reindex(ids, fill_value=0.0).astype(float)
