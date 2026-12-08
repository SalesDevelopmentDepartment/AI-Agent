from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.neighbors import NearestNeighbors

COLS = ["wallet_share", "wallet_gap_log", "gap_categories"]
NEUTRAL = {"wallet_share": 1.0, "wallet_gap_log": 0.0, "gap_categories": 0.0}
SOW_ARM = "sow"
RULE_ARM = "aturan"
SEED = 7


class Wallet:
    def __init__(self, actual: pd.DataFrame, expected: pd.DataFrame, peers: int):
        self.actual = actual
        self.expected = expected
        self.peers = peers

    @property
    def gap(self) -> pd.DataFrame:
        return (self.expected - self.actual).clip(lower=0.0)

    @property
    def empty(self) -> bool:
        return self.actual.empty


def spend(lines: pd.DataFrame, as_of, lookback_days: int, min_days: int) -> tuple[pd.DataFrame, pd.Series]:
    as_of = pd.Timestamp(as_of)
    m = ((lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=int(lookback_days)))
         & lines["account_id"].notna() & lines["category"].notna() & (lines["net_sales"] > 0) & (lines["qty"] > 0))
    w = lines.loc[m, ["account_id", "category", "date", "net_sales"]]
    w = w.assign(account_id=w["account_id"].astype(str), category=w["category"].astype(str))
    days = w.groupby("account_id")["date"].nunique()
    keep = days[days >= int(min_days)].index
    w = w[w["account_id"].isin(keep)]
    s = w.groupby(["account_id", "category"])["net_sales"].sum().unstack().fillna(0.0).astype(float)
    return s, days.reindex(s.index).astype(float)


def _embed(s: pd.DataFrame, days: pd.Series, dims: int) -> np.ndarray:
    total = s.sum(axis=1).to_numpy()
    h = np.sqrt(s.to_numpy() / total[:, None])
    k = int(max(1, min(dims, h.shape[1] - 1, h.shape[0] - 1)))
    z = TruncatedSVD(k, random_state=SEED).fit_transform(h) if h.shape[1] > 1 else h
    z = z / max(float(z.std()), 1e-9)
    size = np.column_stack([np.log(total), np.log(days.to_numpy())])
    size = (size - size.mean(axis=0)) / size.std(axis=0).clip(min=1e-9)
    return np.hstack([z, size * np.sqrt(k / 2.0)]).astype(np.float32)


def wallet(lines: pd.DataFrame, as_of, lookback_days: int = 365, min_days: int = 3, peers: int = 50,
           dims: int = 20, min_members: int = 200) -> Wallet:
    s, days = spend(lines, as_of, lookback_days, min_days)
    if len(s) < max(int(min_members), int(peers) + 1):
        return Wallet(pd.DataFrame(), pd.DataFrame(), int(peers))
    z = _embed(s, days, dims)
    nn = NearestNeighbors(n_neighbors=int(peers) + 1).fit(z)
    _, idx = nn.kneighbors(z)
    cap = s.quantile(0.99).to_numpy()
    v = np.minimum(s.to_numpy(), cap[None, :]).astype(np.float32)
    exp = v[idx[:, 1:]].mean(axis=1)
    return Wallet(s, pd.DataFrame(exp, index=s.index, columns=s.columns), int(peers))


def features(wl: Wallet, min_gap_share: float = 0.1, min_gap_rp: float = 0.0) -> pd.DataFrame:
    if wl.empty:
        return pd.DataFrame(columns=COLS)
    gap = wl.gap
    actual = wl.actual.sum(axis=1)
    g = gap.sum(axis=1)
    wide = (gap >= np.maximum(float(min_gap_rp), float(min_gap_share) * wl.expected)) & (gap > 0)
    out = pd.DataFrame({"wallet_share": actual / (actual + g).replace(0, np.nan), "wallet_gap_log": np.log1p(g),
                        "gap_categories": wide.sum(axis=1).astype(float)}, index=wl.actual.index)
    out.index.name = "account_id"
    return out.fillna(NEUTRAL).astype(float)


def by_category(wl: Wallet, top: int = 10) -> pd.DataFrame:
    cols = ["category", "gap_rp", "members", "actual_rp", "expected_rp"]
    if wl.empty:
        return pd.DataFrame(columns=cols)
    gap = wl.gap
    out = pd.DataFrame({"gap_rp": gap.sum(), "members": (gap > 0).sum(), "actual_rp": wl.actual.sum(),
                        "expected_rp": wl.expected.sum()})
    out = out.sort_values("gap_rp", ascending=False).head(int(top))
    return out.rename_axis("category").reset_index()[cols]


def choice_scores(wl: Wallet) -> pd.DataFrame:
    return wl.expected.where(wl.actual <= 0, 0.0)


def mix(rule: pd.DataFrame, sow_opts: pd.DataFrame, members) -> pd.DataFrame:
    mine = set(map(str, members))
    r = rule.assign(_id=rule["account_id"].astype(str))
    s = sow_opts.assign(_id=sow_opts["account_id"].astype(str))
    s = s[s["_id"].isin(mine)]
    out = pd.concat([r[~r["_id"].isin(set(s["_id"]))], s], ignore_index=True)
    arm = np.where(out["_id"].isin(mine), SOW_ARM, RULE_ARM)
    return out.drop(columns="_id").assign(category_choice=arm).sort_values(["account_id", "rank"]).reset_index(drop=True)


def paired(hit_sow: np.ndarray, hit_rule: np.ndarray) -> dict:
    d = hit_sow.astype(float) - hit_rule.astype(float)
    n = len(d)
    if n < 30:
        return {"available": False, "n": int(n)}
    m = float(d.mean())
    se = float(d.std(ddof=1) / np.sqrt(n))
    return {"available": True, "n": int(n), "hit_sow": float(hit_sow.mean()), "hit_rule": float(hit_rule.mean()),
            "diff": m, "ci": [m - 1.96 * se, m + 1.96 * se], "passes": bool(m - 1.96 * se > 0)}


def backtest(rule: pd.DataFrame, sow_opts: pd.DataFrame, future: pd.DataFrame) -> dict:
    if rule.empty or sow_opts.empty:
        return {"available": False, "n": 0}
    first = lambda o: o.sort_values(["account_id", "rank"]).drop_duplicates("account_id").assign(
        account_id=lambda x: x["account_id"].astype(str)).set_index("account_id")
    r, s = first(rule), first(sow_opts)
    ids = r.index[(r["source"] == "discovery")].intersection(s.index[s["source"] == "discovery"])
    if not len(ids):
        return {"available": False, "n": 0}
    f = future.assign(account_id=future["account_id"].astype(str), category=future["category"].astype(str))
    got = set(zip(f["account_id"], f["category"]))
    hr = np.array([(a, str(c)) in got for a, c in r.loc[ids, "sku_category"].items()])
    hs = np.array([(a, str(c)) in got for a, c in s.loc[ids, "sku_category"].items()])
    res = paired(hs, hr)
    return {**res, "same": float((r.loc[ids, "sku_category"] == s.loc[ids, "sku_category"]).mean())}
