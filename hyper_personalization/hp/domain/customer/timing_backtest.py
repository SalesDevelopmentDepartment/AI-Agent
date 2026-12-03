from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.customer.features import category_features


def gaps(lines: pd.DataFrame, as_of, category: str, lookback_days: int = 730) -> tuple[np.ndarray, np.ndarray]:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["category"] == category) & (lines["ts"] < as_of)
              & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days)) & lines["account_id"].notna() & (lines["qty"] > 0)]
    d = w[["account_id", "date"]].drop_duplicates().sort_values(["account_id", "date"])
    g = d.groupby("account_id")["date"].diff().dt.days.dropna().to_numpy(float)
    open_gap = (as_of.normalize() - d.groupby("account_id")["date"].max()).dt.days.to_numpy(float)
    return np.concatenate([g, open_gap]), np.concatenate([np.ones(len(g)), np.zeros(len(open_gap))])


def kaplan_meier(time: np.ndarray, event: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    order = np.argsort(time)
    t, e = time[order], event[order]
    uniq = np.unique(t[e == 1])
    at_risk = np.array([(t >= u).sum() for u in uniq], dtype=float)
    deaths = np.array([((t == u) & (e == 1)).sum() for u in uniq], dtype=float)
    return uniq, np.cumprod(1 - deaths / np.maximum(at_risk, 1))


def survival_due(elapsed: np.ndarray, times: np.ndarray, surv: np.ndarray, cap: float) -> np.ndarray:
    def s_at(x):
        i = np.searchsorted(times, x, side="right") - 1
        return np.where(i >= 0, surv[np.clip(i, 0, None)], 1.0)
    s_now = s_at(elapsed)
    out = np.full(len(elapsed), cap)
    for k, (e, s) in enumerate(zip(elapsed, s_now)):
        later = np.flatnonzero((times > e) & (surv <= s / 2))
        if len(later):
            out[k] = times[later[0]]
    return out


def predictions(lines: pd.DataFrame, as_of, category: str, shrink_k: float = 3.0) -> pd.DataFrame:
    f, prior = category_features(lines, as_of, category, shrink_k)
    f = f[f["n_cat_purchase_days"] >= 2].copy()
    last = pd.Timestamp(as_of).normalize() - pd.to_timedelta(f["days_since_last_cat"], unit="D")
    raw, _ = category_features(lines, as_of, category, 0.0)
    raw = raw.set_index("account_id")["interval_shrunk"].reindex(f["account_id"]).to_numpy()
    times, surv = kaplan_meier(*gaps(lines, as_of, category))
    elapsed = f["days_since_last_cat"].to_numpy(float)
    due = survival_due(elapsed, times, surv, float(times.max()) if len(times) else float(prior))
    return pd.DataFrame({"account_id": f["account_id"].to_numpy(), "last": last.to_numpy(),
                         "shrunk": last.to_numpy() + pd.to_timedelta(f["interval_shrunk"].to_numpy(), unit="D"),
                         "raw": last.to_numpy() + pd.to_timedelta(raw, unit="D"),
                         "population": last.to_numpy() + pd.Timedelta(days=float(prior)),
                         "survival": last.to_numpy() + pd.to_timedelta(due, unit="D")})


def actual_next(lines: pd.DataFrame, as_of, category: str, horizon_days: int) -> pd.Series:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["category"] == category) & (lines["ts"] >= as_of)
              & (lines["ts"] < as_of + pd.Timedelta(days=horizon_days)) & lines["account_id"].notna() & (lines["qty"] > 0)]
    return w.groupby("account_id")["date"].min()


def score(pred: pd.DataFrame, actual: pd.Series, as_of, tolerance_days: int = 7) -> dict:
    as_of = pd.Timestamp(as_of)
    m = pred.merge(actual.rename("actual"), left_on="account_id", right_index=True)
    out = {"members": int(len(m))}
    for col in ("shrunk", "raw", "population", "survival"):
        p = pd.to_datetime(m[col]).clip(lower=as_of)
        err = (p - pd.to_datetime(m["actual"])).dt.days.abs()
        out[col] = {"mae_days": float(err.mean()) if len(err) else None,
                    "within_tolerance": float((err <= tolerance_days).mean()) if len(err) else None}
    return out


def run(lines: pd.DataFrame, as_of, categories: list[str], horizon_days: int = 90, tolerance_days: int = 7) -> dict:
    t = pd.Timestamp(as_of) - pd.Timedelta(days=horizon_days)
    rows = {c: score(predictions(lines, t, c), actual_next(lines, t, c, horizon_days), t, tolerance_days)
            for c in categories}
    rows = {c: r for c, r in rows.items() if r["members"] > 0}
    if not rows:
        return {"available": False}
    total = sum(r["members"] for r in rows.values())
    agg = {col: float(np.sum([r[col]["mae_days"] * r["members"] for r in rows.values()]) / total)
           for col in ("shrunk", "raw", "population", "survival")}
    return {"available": True, "as_of": str(t.date()), "horizon_days": horizon_days, "tolerance_days": tolerance_days,
            "members": int(total), "mae_days": agg, "best": min(agg, key=agg.get), "categories": rows}
