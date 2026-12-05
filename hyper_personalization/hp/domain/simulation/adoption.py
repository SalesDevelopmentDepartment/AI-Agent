from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

PREFIX = "ADP"
MAX_SHIFT_WEEKS = 6


def is_synthetic(account_id) -> bool:
    return str(account_id).startswith(PREFIX)


def clone_id(k: int, account_id) -> str:
    return f"{PREFIX}{k}|{account_id}"


def _weeks(keys: np.ndarray, seed: int) -> np.ndarray:
    out = np.empty(len(keys), dtype=int)
    for i, key in enumerate(keys):
        h = int.from_bytes(hashlib.sha256(f"{seed}|adopt|{key}".encode()).digest()[:4], "big")
        w = 1 + h % MAX_SHIFT_WEEKS
        out[i] = w if (h >> 8) % 2 else -w
    return out


def _wrap(ts: pd.Series, shift: np.ndarray, hi: pd.Timestamp, span_days: int) -> pd.Series:
    back = (hi - ts.dt.normalize()).dt.days.to_numpy() - shift
    back = np.mod(back, span_days)
    rest = (ts - ts.dt.normalize()).to_numpy()
    return pd.Series(hi.to_datetime64() - pd.to_timedelta(back, unit="D").to_numpy() + rest, index=ts.index)


def grow(accounts: pd.DataFrame, lines: pd.DataFrame, factor: float, seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    copies = max(int(round(float(factor))) - 1, 0)
    info = {"factor": float(factor), "real_members": int(len(accounts)), "synthetic_members": 0}
    if copies == 0 or lines.empty:
        return accounts, lines, info
    hi = lines["date"].max().normalize()
    span = max(((hi - lines["date"].min().normalize()).days + 1) // 7 * 7, 7)
    acc_parts, line_parts = [accounts], [lines]
    ids = accounts["account_id"].astype(str).to_numpy()
    for k in range(1, copies + 1):
        weeks = pd.Series(_weeks(np.char.add(f"{k}|", ids.astype(str)), seed) * 7, index=ids)
        a = accounts.copy()
        a["account_id"] = [clone_id(k, x) for x in ids]
        if "household_id" in a:
            a["household_id"] = [clone_id(k, x) for x in a["household_id"].astype(str)]
        if "join_date" in a:
            j = pd.to_datetime(a["join_date"], errors="coerce")
            a["join_date"] = (j + pd.to_timedelta(weeks.to_numpy(), unit="D")).clip(upper=hi)
        acc_parts.append(a)
        f = lines[lines["account_id"].notna()].copy()
        sid = f["account_id"].astype(str)
        shift = weeks.reindex(sid.to_numpy()).fillna(0).astype(int).to_numpy()
        f["ts"] = _wrap(f["ts"], shift, hi, span)
        f["date"] = f["ts"].dt.normalize()
        f["account_id"] = PREFIX + str(k) + "|" + sid
        f["txn_id"] = PREFIX + str(k) + "|" + f["txn_id"].astype(str)
        line_parts.append(f)
    info["synthetic_members"] = int(copies * len(accounts))
    grown = pd.concat(line_parts, ignore_index=True)
    return pd.concat(acc_parts, ignore_index=True), grown, info
