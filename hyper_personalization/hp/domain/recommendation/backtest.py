from __future__ import annotations

import math

import numpy as np
import pandas as pd

Z95 = 1.96
LOOKBACK_DAYS = 180
POPULAR_DAYS = 90


def _purchases(lines: pd.DataFrame) -> pd.DataFrame:
    h = lines[lines["account_id"].notna() & (lines["qty"] > 0)]
    return h[["account_id", "sku", "date"]].drop_duplicates().astype({"account_id": str, "sku": str})


def _top_k(scores: pd.DataFrame, k: int) -> pd.DataFrame:
    s = scores.sort_values(["account_id", "w"], ascending=[True, False])
    return s[s.groupby("account_id").cumcount() < k][["account_id", "sku"]]


def fold(p: pd.DataFrame, cutoff, horizon_days: int, k: int, half_lives: list[float]) -> pd.DataFrame:
    cutoff = pd.Timestamp(cutoff)
    past = p[(p["date"] < cutoff) & (p["date"] >= cutoff - pd.Timedelta(days=LOOKBACK_DAYS))]
    future = p[(p["date"] >= cutoff) & (p["date"] < cutoff + pd.Timedelta(days=horizon_days))]
    truth = future[["account_id", "sku"]].drop_duplicates()
    users = pd.Index(sorted(set(truth["account_id"]) & set(past["account_id"])), name="account_id")
    if users.empty:
        return pd.DataFrame()
    truth = truth[truth["account_id"].isin(users)]
    n_true = truth.groupby("account_id").size().reindex(users)
    recent = past[past["date"] >= cutoff - pd.Timedelta(days=POPULAR_DAYS)]
    popular = recent.groupby("sku")["account_id"].nunique().sort_values(ascending=False).head(k).index
    out = pd.DataFrame(index=users)
    pop_hits = truth[truth["sku"].isin(popular)].groupby("account_id").size().reindex(users, fill_value=0)
    out["hit_pop"], out["recall_pop"] = (pop_hits > 0).astype(float), pop_hits / n_true
    age = (cutoff - past["date"]).dt.days.to_numpy(float)
    base = past[past["account_id"].isin(users)]
    age = age[past["account_id"].isin(users).to_numpy()]
    for hl in half_lives:
        w = base.assign(w=np.power(0.5, age / hl)).groupby(["account_id", "sku"], as_index=False)["w"].sum()
        rec = _top_k(w, k)
        hits = rec.merge(truth, on=["account_id", "sku"]).groupby("account_id").size().reindex(users, fill_value=0)
        out[f"hit_{hl:g}"], out[f"recall_{hl:g}"] = (hits > 0).astype(float), hits / n_true
    out["cutoff"] = str(cutoff.date())
    return out.reset_index()


def _paired(rows: pd.DataFrame, a: str, b: str) -> dict:
    d = rows[a] - rows[b]
    n, mean = len(d), float(d.mean())
    resid = (d - mean).groupby(rows["account_id"]).sum()
    se = math.sqrt(float((resid ** 2).sum())) / n if n else float("nan")
    return {"diff": mean, "se": se, "ci": [mean - Z95 * se, mean + Z95 * se], "n": int(n),
            "n_accounts": int(rows["account_id"].nunique())}


def backtest(lines: pd.DataFrame, as_of, n_folds: int = 8, step_days: int = 14, horizon_days: int = 14,
             k: int = 10, half_lives: tuple = (7, 14, 30, 60, 90, 180, 365)) -> dict:
    as_of = pd.Timestamp(as_of).normalize()
    last = as_of - pd.Timedelta(days=horizon_days)
    cutoffs = [last - pd.Timedelta(days=step_days * i) for i in reversed(range(n_folds))]
    p = _purchases(lines[lines["ts"] < as_of])
    folds = [fold(p, c, horizon_days, k, list(half_lives)) for c in cutoffs]
    folds = [f for f in folds if len(f)]
    n_tune = max(1, len(folds) // 2)
    if len(folds) < 2:
        return {"as_of": str(as_of.date()), "available": False, "reason": "riwayat transaksi kurang untuk backtest"}
    tune, test = pd.concat(folds[:n_tune]), pd.concat(folds[n_tune:])
    tuning = {f"{hl:g}": float(tune[f"hit_{hl:g}"].mean()) for hl in half_lives}
    best = max(half_lives, key=lambda hl: tuning[f"{hl:g}"])
    h, r = f"hit_{best:g}", f"recall_{best:g}"
    per_fold = [{"cutoff": c, "n_accounts": int(len(g)), "hit_personal": float(g[h].mean()),
                 "hit_popular": float(g["hit_pop"].mean()), "recall_personal": float(g[r].mean()),
                 "recall_popular": float(g["recall_pop"].mean())} for c, g in test.groupby("cutoff")]
    hit, recall = _paired(test, h, "hit_pop"), _paired(test, r, "recall_pop")
    return {"as_of": str(as_of.date()), "available": True, "k": k, "horizon_days": horizon_days,
            "tuning_cutoffs": [f["cutoff"].iloc[0] for f in folds[:n_tune]],
            "test_cutoffs": [f["cutoff"].iloc[0] for f in folds[n_tune:]],
            "half_life_days": best, "tuning_hit_rate": tuning,
            "hit_rate": {"personal": float(test[h].mean()), "popular": float(test["hit_pop"].mean()), **hit},
            "recall": {"personal": float(test[r].mean()), "popular": float(test["recall_pop"].mean()), **recall},
            "per_fold": per_fold, "beats_popular": bool(hit["ci"][0] > 0)}
