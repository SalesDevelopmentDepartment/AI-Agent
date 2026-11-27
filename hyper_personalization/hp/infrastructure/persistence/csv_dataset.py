from __future__ import annotations

from pathlib import Path

import pandas as pd

from hp.domain.sales.transactions import BOOL_COLS, TABLES, validate_columns


def load_dataset(data_dir: str | Path) -> dict[str, pd.DataFrame]:
    data_dir = Path(data_dir)
    ds = {}
    for name in TABLES:
        df = pd.read_csv(data_dir / f"{name}.csv", dtype={"account_id": "string", "household_id": "string",
                                                         "sku": "string", "store_id": "string",
                                                         "home_store_id": "string", "txn_id": "string"})
        validate_columns(name, df)
        ds[name] = df
    for c in BOOL_COLS:
        ds["accounts"][c] = ds["accounts"][c].astype(bool)
    ds["lines"]["ts"] = pd.to_datetime(ds["lines"]["ts"])
    return ds


def save_dataset(ds: dict[str, pd.DataFrame], data_dir: str | Path) -> None:
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    for name in TABLES:
        ds[name].to_csv(data_dir / f"{name}.csv", index=False)
