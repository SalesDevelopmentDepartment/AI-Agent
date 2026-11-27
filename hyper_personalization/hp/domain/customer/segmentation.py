from __future__ import annotations

import numpy as np
import pandas as pd


def _quintile(x: pd.Series, higher_is_better: bool = True) -> pd.Series:
    r = x.rank(pct=True, method="average")
    if not higher_is_better:
        r = 1 - r + 1e-12
    return np.ceil(r * 5).clip(1, 5).astype(int)


def rfm_segments(acct_feats: pd.DataFrame) -> pd.DataFrame:
    df = acct_feats[["account_id", "recency_days", "trips_365", "sales_365"]].copy()
    active = df["trips_365"] > 0
    df["R"] = 0; df["F"] = 0; df["M"] = 0
    df.loc[active, "R"] = _quintile(df.loc[active, "recency_days"], higher_is_better=False)
    df.loc[active, "F"] = _quintile(df.loc[active, "trips_365"])
    df.loc[active, "M"] = _quintile(df.loc[active, "sales_365"])
    R, F = df["R"], df["F"]
    conditions = [
        ~active,
        (R >= 4) & (F >= 4),
        (F >= 4) & (R >= 3),
        (R >= 4) & (F <= 2),
        (R <= 2) & (F >= 3),
        (R <= 2) & (F <= 2),
    ]
    labels = ["Inactive", "Champions", "Loyal", "New/Promising", "At Risk", "Hibernating"]
    df["segment"] = np.select(conditions, labels, default="Needs Attention")
    return df
