from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import gammaln, hyp2f1


def summary(lines: pd.DataFrame, as_of, history_days: int = 365) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=history_days))
              & lines["account_id"].notna()]
    days = w.groupby(["account_id", w["ts"].dt.normalize()])["contribution"].sum().rename("contribution").reset_index()
    g = days.groupby("account_id")
    first, last = g["ts"].min(), g["ts"].max()
    out = pd.DataFrame({"x": g.size() - 1, "t_x": (last - first).dt.days, "T": (as_of.normalize() - first).dt.days})
    rep = days[days["ts"] > days["account_id"].map(first)]
    out["m"] = rep.groupby("account_id")["contribution"].mean().reindex(out.index)
    return out[out["T"] > 0].reset_index()


def _bgnbd_ll(params, x, t_x, T):
    r, alpha, a, b = np.exp(params)
    a1 = gammaln(r + x) - gammaln(r) + r * np.log(alpha)
    a2 = gammaln(a + b) + gammaln(b + x) - gammaln(b) - gammaln(a + b + x)
    a3 = -(r + x) * np.log(alpha + T)
    a4 = np.where(x > 0, np.log(a) - np.log(np.maximum(b + x - 1, 1e-9)) - (r + x) * np.log(alpha + t_x), -np.inf)
    return -np.sum(a1 + a2 + np.logaddexp(a3, a4))


def fit_bgnbd(s: pd.DataFrame) -> dict:
    x, t_x, T = (s[c].to_numpy(float) for c in ("x", "t_x", "T"))
    res = minimize(_bgnbd_ll, np.log([1.0, 30.0, 1.0, 3.0]), args=(x, t_x, T), method="Nelder-Mead",
                   options={"maxiter": 4000, "xatol": 1e-6, "fatol": 1e-6})
    r, alpha, a, b = np.exp(res.x)
    return {"r": r, "alpha": alpha, "a": a, "b": b, "converged": bool(res.success)}


def expected_trips(p: dict, s: pd.DataFrame, t: float) -> np.ndarray:
    r, alpha, a, b = p["r"], p["alpha"], p["a"], p["b"]
    x, t_x, T = (s[c].to_numpy(float) for c in ("x", "t_x", "T"))
    z = t / (alpha + T + t)
    head = (a + b + x - 1) / (a - 1 if abs(a - 1) > 1e-6 else 1e-6)
    num = 1 - ((alpha + T) / (alpha + T + t)) ** (r + x) * hyp2f1(r + x, b + x, a + b + x - 1, z)
    den = 1 + np.where(x > 0, a / np.maximum(b + x - 1, 1e-9) * ((alpha + T) / (alpha + t_x)) ** (r + x), 0.0)
    return np.clip(np.nan_to_num(head * num / den, nan=0.0), 0.0, None)


def p_alive(p: dict, s: pd.DataFrame) -> np.ndarray:
    x, t_x, T = (s[c].to_numpy(float) for c in ("x", "t_x", "T"))
    d = np.where(x > 0, p["a"] / np.maximum(p["b"] + x - 1, 1e-9) * ((p["alpha"] + T) / (p["alpha"] + t_x)) ** (p["r"] + x), 0)
    return 1 / (1 + d)


def _gg_ll(params, x, m):
    pp, q, v = np.exp(params)
    ll = (gammaln(pp * x + q) - gammaln(pp * x) - gammaln(q) + q * np.log(v) + (pp * x - 1) * np.log(m)
          + pp * x * np.log(x) - (pp * x + q) * np.log(x * m + v))
    return -np.sum(ll)


def fit_gamma_gamma(s: pd.DataFrame) -> dict:
    ok = s[(s["x"] > 0) & (s["m"] > 0)]
    res = minimize(_gg_ll, np.log([2.0, 3.0, 50000.0]), args=(ok["x"].to_numpy(float), ok["m"].to_numpy(float)),
                   method="Nelder-Mead", options={"maxiter": 4000})
    p, q, v = np.exp(res.x)
    return {"p": p, "q": q, "v": v, "converged": bool(res.success), "fallback": float(ok["m"].mean())}


def expected_value_per_trip(g: dict, s: pd.DataFrame) -> np.ndarray:
    x, m = s["x"].to_numpy(float), s["m"].fillna(0).to_numpy(float)
    est = (g["p"] * (g["v"] + x * m)) / np.maximum(g["p"] * x + g["q"] - 1, 1e-9)
    return np.where((x > 0) & (m > 0) & (g["q"] > 1), est, g["fallback"])


def forecast(lines: pd.DataFrame, as_of, horizon_days: int = 90) -> pd.DataFrame:
    s = summary(lines, as_of)
    p, g = fit_bgnbd(s), fit_gamma_gamma(s)
    s["expected_trips"] = expected_trips(p, s, horizon_days)
    s["p_alive_bgnbd"] = p_alive(p, s)
    s["value_bgnbd"] = s["expected_trips"] * expected_value_per_trip(g, s)
    s.attrs["params"] = {"bgnbd": p, "gamma_gamma": {k: v for k, v in g.items()}}
    return s
