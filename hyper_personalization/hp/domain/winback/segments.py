from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.offer import arms

TIERS = ("tinggi", "sedang", "rendah")
DEPTHS = (("awal", 3.0), ("jauh", 6.0), ("sangat_jauh", np.inf))
NOT_LAPSED = "not_lapsed_vs_own_cycle"
MESSAGE = "message"
DEFAULTS = {"ladder_days": 10, "voucher_share_of_6m_margin": 0.10, "min_voucher_rp": 5000,
            "budget_per_cycle_rp": None, "reactivation_days": 60, "min_lapse_ratio": 1.5}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("winback") or {})}


def depth(ratio) -> np.ndarray:
    r = np.nan_to_num(np.asarray(ratio, dtype=float), nan=0.0)
    out = np.full(len(r), DEPTHS[-1][0], dtype=object)
    for name, upper in reversed(DEPTHS):
        out[r < upper] = name
    return out


def tier(value: pd.Series) -> np.ndarray:
    v = value.astype(float).fillna(0.0)
    pos = v[v > 0]
    if len(pos) < 3:
        return np.full(len(v), TIERS[1], dtype=object)
    lo, hi = np.quantile(pos, [1 / 3, 2 / 3])
    return np.where(v >= hi, TIERS[0], np.where(v >= lo, TIERS[1], TIERS[2])).astype(object)


def allowance(contribution_365: pd.Series, share: float, cap_rp: float | None) -> np.ndarray:
    a = contribution_365.astype(float).clip(lower=0.0).fillna(0.0).to_numpy() / 2.0 * float(share)
    return np.minimum(a, float(cap_rp)) if cap_rp else a


def frame(lapse: pd.DataFrame, acct: pd.DataFrame, share: float, cap_rp: float | None,
          min_ratio: float) -> pd.DataFrame:
    df = lapse.merge(acct[["account_id", "contribution_365"]], on="account_id", how="left")
    lapsed = df["overdue_ratio"].fillna(0.0) >= float(min_ratio)
    t = np.full(len(df), TIERS[2], dtype=object)
    t[lapsed.to_numpy()] = tier(df.loc[lapsed, "contribution_365"])
    df["value_tier"] = t
    df["depth"] = depth(df["overdue_ratio"])
    df["segment"] = df["value_tier"] + "|" + df["depth"]
    df["allowance_rp"] = allowance(df["contribution_365"], share, cap_rp)
    return df.drop(columns=["contribution_365"])


def lapse_filter(elig: pd.DataFrame, lapse: pd.DataFrame, min_ratio: float) -> pd.DataFrame:
    r = elig["account_id"].map(lapse.set_index("account_id")["overdue_ratio"]).fillna(0.0)
    hit = elig["eligible"].to_numpy(bool) & (r.to_numpy(float) < float(min_ratio))
    out = elig.copy()
    out.loc[hit, "eligible"] = False
    out.loc[hit, "ineligible_reason"] = NOT_LAPSED
    return out


def not_returned(lines: pd.DataFrame, ids: pd.Series, since, until) -> pd.Series:
    m = (lines["ts"] >= pd.Timestamp(since)) & (lines["ts"] < pd.Timestamp(until)) & lines["account_id"].notna()
    came = set(lines.loc[m, "account_id"].astype(str))
    return ~ids.astype(str).isin(came)


def ladder_pick(cands: pd.DataFrame, min_voucher_rp: float, budget_rp: float | None) -> pd.DataFrame:
    c = cands[cands["allowance_rp"] >= float(min_voucher_rp)].sort_values("score", ascending=False)
    if budget_rp:
        c = c[c["allowance_rp"].cumsum() <= float(budget_rp)]
    return c


def visits(lines: pd.DataFrame, ids, start, end) -> pd.Series:
    m = (lines["ts"] >= pd.Timestamp(start)) & (lines["ts"] < pd.Timestamp(end)) & lines["account_id"].notna()
    d = lines.loc[m, ["account_id", "date"]].drop_duplicates()
    n = d.groupby(d["account_id"].astype(str)).size()
    return pd.Series(pd.Index(list(map(str, ids)))).map(n).fillna(0).astype(int).to_numpy()


def label(segment: str) -> str:
    t, d = str(segment).split("|", 1) if "|" in str(segment) else (str(segment), "")
    return f"Nilai {t} · {d.replace('_', ' ')}".strip(" ·")


def as_message(pay: pd.DataFrame) -> pd.DataFrame:
    out = pay.copy()
    out["discount_pct"] = 0
    out["max_units"] = 0
    out["arm"] = arms.MESSAGE_ONLY
    out["benefit"] = MESSAGE
    return out
