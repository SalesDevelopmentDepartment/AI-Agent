from __future__ import annotations

import pandas as pd

from hp.domain.availability import recovery
from hp.domain.substitute import pairs as sbs
from hp.domain.targeting import new_product, sku_personal

_PAIRS: dict = {}


def pairs(lines: pd.DataFrame, as_of, r: dict, products: pd.DataFrame | None) -> pd.DataFrame:
    key = (id(lines), len(lines), str(pd.Timestamp(as_of).date()), int(r["lookback_days"]), int(r["max_skus"]),
           int(r["min_both"]), float(r["same_brand_boost"]), id(products))
    if key not in _PAIRS:
        if len(_PAIRS) > 4:
            _PAIRS.clear()
        p = sbs.substitute_pairs(lines, as_of, int(r["lookback_days"]), int(r["max_skus"]), int(r["min_both"]))
        _PAIRS[key] = sbs.brand_boost(p, products, float(r["same_brand_boost"]))
    return _PAIRS[key]


def stock_status(ds: dict, as_of, r: dict) -> dict:
    so = ds.get("stockout")
    day = ds.get("stock_date")
    if so is None or day is None:
        return {"available": False, "reason": "data stok kosong per toko belum dimuat"}
    age = int((pd.Timestamp(as_of).normalize() - pd.Timestamp(day).normalize()).days)
    if age < 0:
        return {"available": False, "reason": f"data stok bertanggal {pd.Timestamp(day).date()} lebih baru dari tanggal "
                                              "keputusan", "date": str(pd.Timestamp(day).date())}
    if age > int(r["max_stock_age_days"]):
        return {"available": False, "reason": f"data stok terakhir {age} hari lalu (batas {int(r['max_stock_age_days'])})",
                "date": str(pd.Timestamp(day).date())}
    odd = recovery.odd_stores(ds.get("store_sku", pd.DataFrame(columns=["store_id"])), so, float(r["max_store_out_share"]))
    return {"available": True, "date": str(pd.Timestamp(day).date()), "age_days": age, "pairs_out": int(len(so)),
            "odd_stores": odd}


def _brands(products: pd.DataFrame | None) -> pd.Series | None:
    if products is None or "brand" not in products:
        return None
    return products.set_index(products["sku"].astype(str))["brand"].astype(str)


def candidates(ds: dict, lines: pd.DataFrame, as_of, r: dict,
               strict: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, bool]:
    fav = sbs.favourite_skus(lines, as_of, int(r["favourite_days"]), int(r["favorites"]))
    ok = stock_status(ds, as_of, r)["available"] if strict else ds.get("stockout") is not None
    so = ds.get("stockout") if ok else None
    if so is not None:
        odd = recovery.odd_stores(ds["store_sku"], so, float(r["max_store_out_share"]))
        so = so[~so["store_id"].astype(str).isin(odd)]
    risk = recovery.at_risk(fav, ds["accounts"], so, int(r["min_fav_days"]))
    opts = recovery.options(risk, pairs(lines, as_of, r, ds.get("products")), int(r["k"]), _brands(ds.get("products")))
    return fav, risk, opts, ok


def target(ds: dict, lines: pd.DataFrame, cfg: dict, as_of, acct: pd.DataFrame, visits: pd.DataFrame,
           full_gain: float) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    r = recovery.rules(cfg)
    fav, risk, opts, ok = candidates(ds, lines, as_of, r)
    econ = sku_personal.economics(lines, as_of, opts["sku"].unique(), int(r["lookback_days"]))
    chosen, lacks = new_product.pick(opts, ds["accounts"], ds["store_sku"], econ["margin"], cfg["offer"]["discount_pct"],
                                     cfg["eligibility"].get("min_margin_after_discount", 0.0))
    why = pd.concat([recovery.failed(fav, risk, opts, ok), lacks])
    v = visits.set_index(visits["account_id"].astype(str))
    elig = new_product.eligibility(ds["accounts"], acct, ds["store_sku"], chosen, why[~why.index.duplicated(keep="last")],
                                   v["overdue_ratio"], cfg["eligibility"], r)
    catf = new_product.score_frame(chosen, v["interval_shrunk"], full_gain)
    if "anchor_sku" in chosen:
        catf["anchor_sku"] = chosen["anchor_sku"].astype(str).to_numpy()
    catf = catf.assign(account_id=catf["account_id"].astype(elig["account_id"].dtype))
    return elig, catf, recovery.summary(fav, risk, chosen)
