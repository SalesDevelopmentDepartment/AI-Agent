from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.preference import ppi

BRAND_WEIGHT = 0.5
TOP_BRANDS = 3
PPI_ARM = "ppi"
RULE_ARM = "aturan"


class Profile:
    def __init__(self, lines: pd.DataFrame, products: pd.DataFrame, as_of, pp: pd.DataFrame,
                 lookback_days: int = 365):
        w = ppi.window(lines, as_of, lookback_days)
        a = ppi._attrs(products)
        price = (w.groupby("sku")["net_sales"].sum() / w.groupby("sku")["qty"].sum()).where(lambda s: s > 0)
        cat = w.drop_duplicates("sku").set_index("sku")["category"].reindex(price.index)
        self.rel = np.log(price / price.groupby(cat).transform("median"))
        self.brand = a["brand"]
        self.imported = a["imported"]
        wb = w.assign(brand=w["sku"].map(a["brand"]))
        b = wb.groupby(["account_id", "brand"])["net_sales"].sum().reset_index()
        b = b.sort_values(["account_id", "net_sales"], ascending=[True, False]).groupby("account_id").head(TOP_BRANDS)
        self.brands = set(zip(b["account_id"], b["brand"]))
        self.pp = pp


def score(opts: pd.DataFrame, prof: Profile) -> pd.Series:
    ids = opts["account_id"].astype(str)
    sku = opts["sku"].astype(str)
    target = np.log(ids.map(prof.pp["price_index"]).fillna(1.0).clip(lower=1e-6))
    fit = -(sku.map(prof.rel).fillna(0.0) - target).abs()
    brand = pd.Series([(i, b) in prof.brands for i, b in zip(ids, sku.map(prof.brand))], index=opts.index, dtype=float)
    imp = np.where(sku.map(prof.imported).fillna(False).astype(bool), 1.0, -1.0) * ids.map(prof.pp["import_rel"]).fillna(0.0)
    return fit + BRAND_WEIGHT * brand + imp - 0.001 * opts["rank"].astype(float)


def rerank(opts: pd.DataFrame, prof: Profile, members=None) -> pd.DataFrame:
    if opts.empty:
        return opts
    o = opts.assign(_s=score(opts, prof))
    if members is not None:
        mine = o["account_id"].astype(str).isin(set(map(str, members)))
        o.loc[~mine, "_s"] = -o.loc[~mine, "rank"].astype(float)
    o = o.sort_values(["account_id", "_s"], ascending=[True, False])
    o["rank"] = o.groupby("account_id").cumcount()
    return o.drop(columns="_s").reset_index(drop=True)


def paired(hit_ppi: np.ndarray, hit_rule: np.ndarray) -> dict:
    d = hit_ppi.astype(float) - hit_rule.astype(float)
    n = len(d)
    if n < 30:
        return {"available": False, "n": int(n)}
    se = float(d.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
    m = float(d.mean())
    return {"available": True, "n": int(n), "hit_ppi": float(hit_ppi.mean()), "hit_rule": float(hit_rule.mean()),
            "diff": m, "ci": [m - 1.96 * se, m + 1.96 * se], "passes": bool(m - 1.96 * se > 0)}


def backtest_options(opts: pd.DataFrame, prof: Profile, future: pd.DataFrame) -> dict:
    if opts.empty:
        return {"available": False, "n": 0}
    f = future.assign(account_id=future["account_id"].astype(str), sku=future["sku"].astype(str))
    in_cat = set(zip(f["account_id"], f["category"]))
    bought = set(zip(f["account_id"], f["sku"]))
    o = opts.assign(account_id=opts["account_id"].astype(str))
    o = o[[(a, c) in in_cat for a, c in zip(o["account_id"], o["sku_category"])]]
    if o.empty:
        return {"available": False, "n": 0}
    rule = o.sort_values(["account_id", "rank"]).drop_duplicates("account_id")
    mine = rerank(o, prof).drop_duplicates("account_id")
    r = rule.set_index("account_id")["sku"]
    p = mine.set_index("account_id")["sku"].reindex(r.index)
    hr = np.array([(a, s) in bought for a, s in r.items()])
    hp_ = np.array([(a, s) in bought for a, s in p.items()])
    return paired(hp_, hr)


def rerank_alternatives(alts: pd.DataFrame, prof: Profile, k: int) -> pd.DataFrame:
    if alts.empty:
        return alts
    o = alts.rename(columns={"substitute": "_sub", "sku": "_fav"}).assign(rank=alts["alt_rank"] - 1)
    o = o.rename(columns={"_sub": "sku"})
    o = o.assign(_s=score(o, prof)).sort_values(["account_id", "_fav", "_s"], ascending=[True, True, False])
    o["alt_rank"] = o.groupby(["account_id", "_fav"]).cumcount() + 1
    o = o[o["alt_rank"] <= int(k)].rename(columns={"sku": "substitute", "_fav": "sku"})
    return o[["account_id", "category", "sku", "substitute", "score", "alt_rank"]].reset_index(drop=True)
