from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

YEAR_DAYS = 364
RECENT_WEEKS = 13
PREFIX = "PRJ|"
MAX_HORIZON_DAYS = 364


def _pick(keys: np.ndarray, seed: int, n: int) -> np.ndarray:
    return np.array([int.from_bytes(hashlib.sha256(f"{seed}|proj|{k}".encode()).digest()[:4], "big") % n
                     for k in keys], dtype=int)


def _shift(f: pd.DataFrame, days: np.ndarray, block: np.ndarray) -> pd.DataFrame:
    d = pd.to_timedelta(days, unit="D")
    out = f.copy()
    out["ts"] = out["ts"].to_numpy() + d.to_numpy()
    out["date"] = out["date"].to_numpy() + d.to_numpy()
    out["txn_id"] = PREFIX + pd.Series(block, index=out.index).astype(str) + "|" + out["txn_id"].astype(str)
    return out


def established(lines: pd.DataFrame, data_end) -> pd.Index:
    first = lines.groupby("account_id")["date"].min()
    return first.index[first <= pd.Timestamp(data_end) - pd.Timedelta(days=YEAR_DAYS)]


def project(lines: pd.DataFrame, data_end, until, seed: int = 0, recent_weeks: int = RECENT_WEEKS) -> pd.DataFrame:
    start = pd.Timestamp(data_end).normalize() + pd.Timedelta(days=1)
    until = pd.Timestamp(until).normalize()
    if until < start:
        return lines.iloc[0:0].copy()
    if (until - start).days >= MAX_HORIZON_DAYS:
        raise ValueError(f"Proyeksi paling jauh {MAX_HORIZON_DAYS} hari setelah data terakhir")
    n_blocks = (until - start).days // 7 + 1
    old = established(lines, data_end)
    is_old = lines["account_id"].isin(old).to_numpy()
    parts = []
    src0 = start - pd.Timedelta(days=YEAR_DAYS)
    a = lines[is_old & (lines["date"] >= src0) & (lines["date"] < src0 + pd.Timedelta(days=7 * n_blocks))]
    if len(a):
        block = ((a["date"] - src0).dt.days // 7).to_numpy()
        parts.append(_shift(a, np.full(len(a), YEAR_DAYS), block))
    recent_start = start - pd.Timedelta(days=7 * recent_weeks)
    r = lines[~is_old & (lines["date"] >= recent_start) & (lines["date"] < start)]
    if len(r):
        r = r.assign(_j=((r["date"] - recent_start).dt.days // 7).to_numpy())
        accounts = r["account_id"].astype(str).unique()
        choice = pd.DataFrame({"account_id": np.repeat(accounts, n_blocks), "_k": np.tile(np.arange(n_blocks), len(accounts))})
        choice["_j"] = _pick((choice["account_id"] + "|" + choice["_k"].astype(str)).to_numpy(), seed, recent_weeks)
        m = r.assign(account_id=r["account_id"].astype(str)).merge(choice, on=["account_id", "_j"], how="inner")
        days = (7 * (recent_weeks + m["_k"].to_numpy() - m["_j"].to_numpy())).astype(int)
        p = _shift(m.drop(columns=["_j", "_k"]), days, m["_k"].to_numpy())
        p["account_id"] = p["account_id"].astype(lines["account_id"].dtype)
        parts.append(p)
    if not parts:
        return lines.iloc[0:0].copy()
    out = pd.concat(parts, ignore_index=True)
    out = out[(out["date"] >= start) & (out["date"] <= until)]
    return out[lines.columns].reset_index(drop=True)


def extend(lines: pd.DataFrame, until, seed: int = 0) -> tuple[pd.DataFrame, dict]:
    data_end = lines["date"].max()
    p = project(lines, data_end, until, seed)
    info = {"data_end": str(pd.Timestamp(data_end).date()), "until": str(pd.Timestamp(until).date()),
            "projected_lines": int(len(p)), "established_members": int(len(established(lines, data_end))),
            "members": int(lines["account_id"].nunique())}
    return pd.concat([lines, p], ignore_index=True), info
