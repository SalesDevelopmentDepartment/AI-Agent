from __future__ import annotations

import numpy as np
import pandas as pd

DEFAULTS = {"pressure_window_days": 28, "fatigue_view_decay": 0.08, "optout_base": 0.002,
            "optout_per_contact": 0.004, "complaint_share": 0.15}


def params(scenario: dict) -> dict:
    return {**DEFAULTS, **{k: scenario[k] for k in DEFAULTS if k in scenario}}


def prior_contacts(v: pd.DataFrame, window_days: int) -> np.ndarray:
    if v.empty:
        return np.zeros(0, dtype=int)
    f = pd.DataFrame({"a": v["account_id"].astype(str).to_numpy(),
                      "t": pd.to_datetime(v["valid_from"]).to_numpy(), "i": np.arange(len(v))})
    out = np.zeros(len(v), dtype=int)
    w = np.timedelta64(int(window_days), "D")
    for _, g in f.groupby("a", sort=False):
        if len(g) == 1:
            continue
        t = g["t"].to_numpy()
        order = np.argsort(t, kind="stable")
        ts, idx = t[order], g["i"].to_numpy()[order]
        lo = np.searchsorted(ts, ts - w, side="left")
        same = np.searchsorted(ts, ts, side="left")
        out[idx] = same - lo
    return out


def view_factor(contacts: np.ndarray, p: dict) -> np.ndarray:
    return np.power(1.0 - float(p["fatigue_view_decay"]), np.asarray(contacts, dtype=float))


def optout_probability(contacts: np.ndarray, p: dict) -> np.ndarray:
    c = np.asarray(contacts, dtype=float)
    return np.clip(float(p["optout_base"]) + float(p["optout_per_contact"]) * c, 0.0, 1.0)


def feedback(v: pd.DataFrame, delivered: np.ndarray, contacts: np.ndarray, p: dict, u_opt: np.ndarray,
             u_complaint: np.ndarray) -> pd.DataFrame:
    prob = optout_probability(contacts, p)
    opt = np.asarray(delivered, dtype=bool) & (u_opt < prob)
    complaint = opt & (u_complaint < float(p["complaint_share"]))
    days = np.maximum(v["valid_days"].to_numpy(float), 1.0) if "valid_days" in v else np.full(len(v), 14.0)
    ts = pd.to_datetime(v["valid_from"]).to_numpy() + (np.floor(u_opt / np.maximum(prob, 1e-9) * days)
                                                       .clip(0, days - 1) * 86400 + 72000).astype("timedelta64[s]")
    return pd.DataFrame({"contacts_window": np.asarray(contacts, dtype=int), "opted_out": opt, "complaint": complaint,
                         "optout_ts": pd.to_datetime(np.where(opt, ts, np.datetime64("NaT", "s")))}, index=v.index)
