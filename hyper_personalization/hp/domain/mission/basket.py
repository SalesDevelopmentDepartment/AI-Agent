from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.metrics import silhouette_score

COLS = ["mom_quick_share", "mom_stock_share", "mom_diversity", "mom_basket_log", "mom_weekend_share"]
NEUTRAL = {"mom_quick_share": 0.0, "mom_stock_share": 0.0, "mom_diversity": 0.0, "mom_basket_log": 0.0,
           "mom_weekend_share": 2.0 / 7.0}
QUICK, STOCK = "isi ulang cepat", "belanja besar"
DEFAULTS = {"lookback_days": 180, "k_min": 3, "k_max": 6, "dims": 8, "sample": 20000, "min_trips": 2000}
SEED = 7


def trips(lines: pd.DataFrame, as_of, lookback_days: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    m = ((lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=int(lookback_days)))
         & lines["account_id"].notna() & (lines["net_sales"] > 0) & (lines["qty"] > 0))
    w = lines.loc[m, ["txn_id", "account_id", "ts", "category", "net_sales"]]
    if w.empty:
        return pd.DataFrame()
    g = w.groupby("txn_id")
    t = pd.DataFrame({"account_id": g["account_id"].first().astype(str), "ts": g["ts"].min(),
                      "spend": g["net_sales"].sum(), "lines": g.size(), "cats": g["category"].nunique()})
    t["hour"] = t["ts"].dt.hour
    t["weekend"] = t["ts"].dt.day_of_week >= 5
    share = w.groupby(["txn_id", "category"])["net_sales"].sum().unstack().fillna(0.0)
    return t.join(share.div(share.sum(axis=1), axis=0).add_prefix("c::"))


class Encoder:
    def __init__(self, t: pd.DataFrame, dims: int):
        self.cats = list(t.filter(like="c::").columns)
        c = t[self.cats].to_numpy(float)
        k = int(max(1, min(dims, c.shape[1] - 1)))
        self.svd = TruncatedSVD(k, random_state=SEED).fit(np.sqrt(c)) if c.shape[1] > 1 else None
        x = self._raw(t)
        self.mu, self.sd = x.mean(axis=0), x.std(axis=0).clip(min=1e-9)

    def _raw(self, t: pd.DataFrame) -> np.ndarray:
        c = np.sqrt(t.reindex(columns=self.cats, fill_value=0.0).to_numpy(float))
        z = self.svd.transform(c) if self.svd is not None else c
        size = np.column_stack([np.log1p(t["spend"]), np.log1p(t["lines"]), t["cats"],
                                np.sin(t["hour"] / 24 * 2 * np.pi), np.cos(t["hour"] / 24 * 2 * np.pi),
                                t["weekend"].astype(float)])
        return np.hstack([z, size])

    def transform(self, t: pd.DataFrame) -> np.ndarray:
        return (self._raw(t) - self.mu) / self.sd


def _name(t: pd.DataFrame, labels: np.ndarray) -> dict:
    prof = t.assign(m=labels).groupby("m").agg(spend=("spend", "median"), cats=("cats", "median"))
    names = {}
    quick, stock = prof["spend"].idxmin(), prof["spend"].idxmax()
    shares = t.filter(like="c::").groupby(labels).mean()
    for m in prof.index:
        if m == quick:
            names[m] = QUICK
        elif m == stock:
            names[m] = STOCK
        else:
            names[m] = "fokus " + shares.loc[m].idxmax().removeprefix("c::")
    seen = {}
    for m, n in names.items():
        seen[n] = seen.get(n, 0) + 1
        if seen[n] > 1:
            names[m] = f"{n} {seen[n]}"
    return names


def fit(t: pd.DataFrame, r: dict | None = None) -> dict | None:
    r = {**DEFAULTS, **(r or {})}
    if len(t) < int(r["min_trips"]):
        return None
    s = t.sample(min(len(t), int(r["sample"])), random_state=SEED)
    enc = Encoder(s, int(r["dims"]))
    x = enc.transform(s)
    best = None
    for k in range(int(r["k_min"]), int(r["k_max"]) + 1):
        km = KMeans(k, n_init=4, random_state=SEED).fit(x)
        sc = silhouette_score(x, km.labels_, sample_size=min(len(x), 5000), random_state=SEED)
        if best is None or sc > best[0]:
            best = (sc, km)
    sc, km = best
    labels = km.predict(enc.transform(t))
    names = _name(t, labels)
    return {"labels": pd.Series([names[m] for m in labels], index=t.index), "k": int(km.n_clusters),
            "silhouette": float(sc)}


def features(t: pd.DataFrame, labels: pd.Series) -> pd.DataFrame:
    d = t[["account_id", "spend", "weekend"]].assign(mission=labels)
    share = pd.crosstab(d["account_id"], d["mission"], normalize="index")
    ent = -(share * np.log(share.where(share > 0, 1.0))).sum(axis=1)
    g = d.groupby("account_id")
    out = pd.DataFrame({"mom_quick_share": share.get(QUICK, 0.0), "mom_stock_share": share.get(STOCK, 0.0),
                        "mom_diversity": ent, "mom_basket_log": np.log1p(g["spend"].median()),
                        "mom_weekend_share": g["weekend"].mean().astype(float)})
    out.index = out.index.astype(str)
    out.index.name = "account_id"
    return out[COLS].fillna(NEUTRAL).astype(float)


def summary(t: pd.DataFrame, labels: pd.Series, top: int = 3) -> list[dict]:
    d = t.assign(mission=labels)
    cats = d.filter(like="c::")
    rows = []
    for m, g in d.groupby("mission"):
        mean = cats.loc[g.index].mean().sort_values(ascending=False)
        rows.append({"mission": str(m), "trips": int(len(g)), "share": float(len(g) / len(d)),
                     "spend_median": float(g["spend"].median()), "items_median": float(g["lines"].median()),
                     "peak_hour": int(g["hour"].mode().iloc[0]), "weekend": float(g["weekend"].mean()),
                     "top": [c.removeprefix("c::") for c in mean.index[:top]]})
    return sorted(rows, key=lambda x: -x["share"])
