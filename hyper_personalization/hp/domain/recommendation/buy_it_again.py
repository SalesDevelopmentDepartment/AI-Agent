from __future__ import annotations

import numpy as np
import pandas as pd


def recommend(lines: pd.DataFrame, as_of, k: int = 10, half_life_days: float = 30.0,
              lookback_days: int = 180) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    h = lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
              & lines["account_id"].notna() & (lines["qty"] > 0)]
    d = h[["account_id", "sku", "date"]].drop_duplicates()
    age = (as_of.normalize() - d["date"]).dt.days.to_numpy(float)
    d = d.assign(w=np.power(0.5, age / half_life_days))
    s = d.groupby(["account_id", "sku"], as_index=False)["w"].sum()
    s = s.sort_values(["account_id", "w"], ascending=[True, False])
    s["rank"] = s.groupby("account_id").cumcount() + 1
    return s[s["rank"] <= k].rename(columns={"w": "score"}).reset_index(drop=True)


def popularity(lines: pd.DataFrame, as_of, k: int = 10, lookback_days: int = 90) -> list[str]:
    as_of = pd.Timestamp(as_of)
    h = lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
              & lines["account_id"].notna() & (lines["qty"] > 0)]
    return h.groupby("sku")["account_id"].nunique().sort_values(ascending=False).head(k).index.tolist()


def evaluate(lines: pd.DataFrame, as_of, horizon_days: int = 14, k: int = 10,
             half_life_days: float = 30.0) -> dict:
    as_of = pd.Timestamp(as_of)
    fut = lines[(lines["ts"] >= as_of) & (lines["ts"] < as_of + pd.Timedelta(days=horizon_days))
                & lines["account_id"].notna() & (lines["qty"] > 0)]
    truth = {u: set(map(str, g)) for u, g in fut.groupby("account_id")["sku"]}
    recs = recommend(lines, as_of, k=k, half_life_days=half_life_days)
    rec_sets = {u: list(map(str, g)) for u, g in recs.groupby("account_id")["sku"]}
    pop = [str(v) for v in popularity(lines, as_of, k=k)]
    users = [u for u in truth if u in rec_sets]

    def metrics(get_list):
        rec_, prec_, hit_ = [], [], []
        for u in users:
            t, r = truth[u], get_list(u)
            inter = len(t.intersection(r))
            rec_.append(inter / len(t)); prec_.append(inter / k); hit_.append(inter > 0)
        return {f"recall@{k}": float(np.mean(rec_)), f"precision@{k}": float(np.mean(prec_)),
                f"hit_rate@{k}": float(np.mean(hit_))}

    return {
        "as_of": str(as_of.date()), "horizon_days": horizon_days, "n_eval_accounts": int(len(users)),
        "personal_frequency_recency": metrics(lambda u: rec_sets[u]),
        "popularity_baseline": metrics(lambda u: pop),
        "catatan": "Metrik offline mengukur akurasi pembelian ulang, bukan dampak incremental.",
    }
