from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.lifecycle import stage
from hp.domain.mission import basket
from hp.domain.wallet import sow

INTERNAL_SUPPLIER = "999999"
BASE = ["brand_loyalty", "price_index", "import_rel", "own_brand_rel", "promo_rel", "online_share"]
PACK = "pack_index"
NEUTRAL = {"brand_loyalty": 0.0, "price_index": 1.0, "import_rel": 0.0, "own_brand_rel": 0.0, "promo_rel": 0.0,
           "online_share": 0.0, PACK: 1.0}
TIERS = ((0.9, "hemat"), (1.1, "menengah"), (np.inf, "premium"))
PACK_MIN_COVERAGE = 0.8


def columns(pack: bool) -> list[str]:
    return BASE + ([PACK] if pack else [])


def tier(price_index: pd.Series) -> pd.Series:
    out = pd.Series("menengah", index=price_index.index, dtype=object)
    lo, hi = TIERS[0][0], TIERS[1][0]
    out[price_index < lo] = "hemat"
    out[price_index > hi] = "premium"
    return out


def _attrs(products: pd.DataFrame) -> pd.DataFrame:
    p = products.assign(sku=products["sku"].astype(str)).drop_duplicates("sku").set_index("sku")
    src = p["source_type"].astype(str).str.upper() if "source_type" in p else pd.Series("", index=p.index)
    sup = p["supplier"].astype(str) if "supplier" in p else pd.Series("", index=p.index)
    weight = pd.to_numeric(p["weight"], errors="coerce") if "weight" in p else pd.Series(np.nan, index=p.index)
    return pd.DataFrame({"brand": p["brand"].astype(str) if "brand" in p else "", "imported": src.str.startswith("IMPORT"),
                         "own": sup == INTERNAL_SUPPLIER, "weight": weight.where(weight > 0)})


def window(lines: pd.DataFrame, as_of, lookback_days: int = 365) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    m = ((lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=int(lookback_days))) & (lines["qty"] > 0)
         & lines["account_id"].notna() & lines["sku"].notna() & (lines["net_sales"] > 0))
    cols = [c for c in ("account_id", "sku", "category", "net_sales", "qty", "discount_total", "online") if c in lines]
    return lines.loc[m, cols].assign(account_id=lambda x: x["account_id"].astype(str), sku=lambda x: x["sku"].astype(str))


def pack_coverage(lines: pd.DataFrame, products: pd.DataFrame, as_of, lookback_days: int = 365) -> float:
    w = window(lines, as_of, lookback_days)
    if w.empty:
        return 0.0
    has = w["sku"].map(_attrs(products)["weight"]).notna()
    return float(w.loc[has, "net_sales"].sum() / w["net_sales"].sum())


def _relative(w: pd.DataFrame, flag: str, spend: pd.Series) -> pd.Series:
    cat_rate = w.groupby("category").apply(lambda g: (g["net_sales"] * g[flag]).sum() / g["net_sales"].sum(),
                                           include_groups=False)
    mix = w.groupby(["account_id", "category"])["net_sales"].sum().reset_index()
    expected = (mix["net_sales"] * mix["category"].map(cat_rate)).groupby(mix["account_id"]).sum() / spend
    actual = (w["net_sales"] * w[flag]).groupby(w["account_id"]).sum() / spend
    return (actual - expected).fillna(0.0)


def features(lines: pd.DataFrame, products: pd.DataFrame, as_of, lookback_days: int = 365,
             pack: bool = False) -> pd.DataFrame:
    w = window(lines, as_of, lookback_days)
    cols = columns(pack)
    if w.empty:
        return pd.DataFrame(columns=cols)
    a = _attrs(products)
    w = w.assign(brand=w["sku"].map(a["brand"]).fillna(""), imported=w["sku"].map(a["imported"]).fillna(False),
                 own=w["sku"].map(a["own"]).fillna(False),
                 promo=(w["discount_total"].fillna(0.0) > 0) if "discount_total" in w else False,
                 online=w["online"].fillna(False).astype(bool) if "online" in w else False)
    spend = w.groupby("account_id")["net_sales"].sum()
    out = pd.DataFrame(index=spend.index)
    bc = w.groupby(["account_id", "category", "brand"])["net_sales"].sum().reset_index()
    top = bc.groupby(["account_id", "category"])["net_sales"].agg(["max", "sum"])
    out["brand_loyalty"] = ((top["max"]).groupby(level=0).sum() / top["sum"].groupby(level=0).sum()).reindex(out.index)
    price = (w.groupby("sku")["net_sales"].sum() / w.groupby("sku")["qty"].sum()).where(lambda s: s > 0)
    cat = w.drop_duplicates("sku").set_index("sku")["category"]
    rel = np.log(price / price.groupby(cat.reindex(price.index)).transform("median"))
    lr = w["sku"].map(rel)
    ok = lr.notna()
    out["price_index"] = np.exp((w.loc[ok, "net_sales"] * lr[ok]).groupby(w.loc[ok, "account_id"]).sum()
                                / w.loc[ok].groupby("account_id")["net_sales"].sum()).reindex(out.index)
    out["import_rel"] = _relative(w, "imported", spend)
    out["own_brand_rel"] = _relative(w, "own", spend)
    out["promo_rel"] = _relative(w, "promo", spend)
    out["online_share"] = ((w["net_sales"] * w["online"]).groupby(w["account_id"]).sum() / spend).reindex(out.index)
    if pack:
        wt = w["sku"].map(a["weight"])
        pk = np.log(wt / wt.groupby(w["category"]).transform("median"))
        g = pk.notna()
        out[PACK] = np.exp((w.loc[g, "net_sales"] * pk[g]).groupby(w.loc[g, "account_id"]).sum()
                           / w.loc[g].groupby("account_id")["net_sales"].sum()).reindex(out.index)
    out.index.name = "account_id"
    return out[cols].fillna({c: NEUTRAL[c] for c in cols}).astype(float)


def join(x: pd.DataFrame, pp: pd.DataFrame | None) -> pd.DataFrame:
    if pp is None:
        return x
    cols = [c for c in pp.columns if c not in x.columns]
    out = x.join(pp[cols], how="left")
    fill = {**NEUTRAL, **sow.NEUTRAL, **stage.NEUTRAL, **basket.NEUTRAL}
    return out.fillna({c: fill.get(c, 0.0) for c in cols})


def stability(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    both = a.index.intersection(b.index)
    if len(both) < 30:
        return {}
    return {c: float(a.loc[both, c].corr(b.loc[both, c], method="spearman")) for c in a.columns
            if c in b.columns and a.loc[both, c].nunique() > 1 and b.loc[both, c].nunique() > 1}
