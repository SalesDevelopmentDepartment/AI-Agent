from __future__ import annotations

import math

import pandas as pd

Z95 = 1.96


def access_table(frame: pd.DataFrame, group_col: str) -> pd.DataFrame:
    d = frame[frame["eligible"]].copy()
    d["voucher_value"] = d["recipient"] * d["face_value"]
    d["discount_received"] = d["discount_pct"].where(d["recipient"])
    g = d.groupby(group_col, dropna=False)
    out = pd.DataFrame({
        "n_eligible": g.size(),
        "n_recipient": g["recipient"].sum(),
        "discount_pct_avg": g["discount_received"].mean(),
        "voucher_value_per_eligible": g["voucher_value"].mean(),
    }).reset_index().rename(columns={group_col: "group"})
    out["group"] = out["group"].fillna("tidak diketahui").astype(str)
    out["access_rate"] = out["n_recipient"] / out["n_eligible"]
    return out


def coverage_table(frame: pd.DataFrame, group_col: str) -> pd.DataFrame:
    g = frame.groupby(group_col, dropna=False)
    out = pd.DataFrame({"n_members": g.size(), "n_eligible": g["eligible"].sum()}).reset_index()
    out = out.rename(columns={group_col: "group"})
    out["group"] = out["group"].fillna("tidak diketahui").astype(str)
    out["coverage_rate"] = out["n_eligible"] / out["n_members"]
    return out


def flag_disparities(table: pd.DataFrame, overall_rate: float, min_ratio: float, min_group_size: int) -> pd.DataFrame:
    t = table.copy()
    t["access_ratio"] = t["access_rate"] / overall_rate if overall_rate > 0 else float("nan")
    se = (t["access_rate"] * (1 - t["access_rate"]) / t["n_eligible"]).map(math.sqrt)
    t["access_rate_upper95"] = t["access_rate"] + Z95 * se
    t["flagged"] = ((t["n_eligible"] >= min_group_size) & (overall_rate > 0)
                    & (t["access_rate_upper95"] < min_ratio * overall_rate))
    return t
