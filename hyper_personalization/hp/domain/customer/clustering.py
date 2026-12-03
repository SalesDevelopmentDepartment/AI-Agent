from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.customer.features import account_features
from hp.domain.customer.segmentation import rfm_segments

FEATURES = ["recency_days", "trips_365", "sales_365", "contribution_365", "avg_basket_365"]


def matrix(acct: pd.DataFrame) -> pd.DataFrame:
    a = acct[acct["trips_365"] > 0].set_index("account_id")
    return np.log1p(a[FEATURES].clip(lower=0).fillna(0.0))


def kmeans(X: np.ndarray, k: int, seed: int = 7, n_init: int = 4, iters: int = 50) -> tuple[np.ndarray, np.ndarray]:
    best = None
    rng = np.random.default_rng(seed)
    for _ in range(n_init):
        c = X[rng.choice(len(X), size=k, replace=False)]
        for _ in range(iters):
            lab = np.argmin(((X[:, None, :] - c[None, :, :]) ** 2).sum(axis=2), axis=1)
            new = np.array([X[lab == j].mean(axis=0) if (lab == j).any() else c[j] for j in range(k)])
            if np.allclose(new, c):
                break
            c = new
        inertia = float(((X - c[lab]) ** 2).sum())
        if best is None or inertia < best[0]:
            best = (inertia, c, lab)
    return best[1], best[2]


def separation(X: np.ndarray, labels) -> float:
    labels = np.asarray(labels)
    total = ((X - X.mean(axis=0)) ** 2).sum()
    between = sum((labels == g).sum() * ((X[labels == g].mean(axis=0) - X.mean(axis=0)) ** 2).sum()
                  for g in np.unique(labels))
    return float(between / total) if total > 0 else 0.0


def compare(lines: pd.DataFrame, as_of, k: int = 6, gap_days: int = 28) -> dict:
    t0 = pd.Timestamp(as_of) - pd.Timedelta(days=gap_days)
    a0, a1 = account_features(lines, t0), account_features(lines, as_of)
    m0, m1 = matrix(a0), matrix(a1)
    mu, sd = m0.mean(), m0.std().replace(0, 1.0)
    X0, X1 = ((m0 - mu) / sd).to_numpy(float), ((m1 - mu) / sd).to_numpy(float)
    c, lab0 = kmeans(X0, k)
    lab1 = np.argmin(((X1[:, None, :] - c[None, :, :]) ** 2).sum(axis=2), axis=1)
    km0, km1 = pd.Series(lab0, index=m0.index), pd.Series(lab1, index=m1.index)
    r0 = rfm_segments(a0).set_index("account_id")["segment"].reindex(m0.index)
    r1 = rfm_segments(a1).set_index("account_id")["segment"].reindex(m1.index)
    both = m0.index.intersection(m1.index)
    profile = pd.DataFrame(np.expm1(c * sd.to_numpy() + mu.to_numpy()), columns=FEATURES).round(0)
    profile["members"] = np.bincount(lab1, minlength=k)
    return {"as_of": str(pd.Timestamp(as_of).date()), "k": k, "members": int(len(m1)),
            "stability_kmeans": float((km0.reindex(both) == km1.reindex(both)).mean()),
            "stability_rfm": float((r0.reindex(both) == r1.reindex(both)).mean()),
            "separation_kmeans": separation(X1, lab1), "separation_rfm": separation(X1, r1.to_numpy()),
            "profiles": profile.reset_index().rename(columns={"index": "cluster"}).to_dict(orient="records"),
            "assignments": km1}
