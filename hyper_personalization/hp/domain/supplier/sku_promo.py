from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.customer.features import category_features
from hp.domain.preference.ppi import INTERNAL_SUPPLIER

PROGRAM = "supplier"
UNIT = "sku"
EXISTING = "existing"
SWITCH = "switch"
SWITCH_LOWERS_MARGIN = "switch_lowers_margin"
NOT_CATEGORY_BUYER = "no_purchase_in_promo_category"
NO_HISTORY = "no_sales_history"
COLUMNS = ["account_id", "sku", "sku_category", "n_sku_days", "affinity", "interval_shrunk", "days_since_last_sku",
           "overdue_ratio", "source", "usual_sku", "reason"]


def is_supplier_sku(cfg: dict) -> bool:
    return cfg.get("program") == PROGRAM and (cfg.get("offer") or {}).get("unit") == UNIT


def is_sku_promo(promo: dict) -> bool:
    return bool(promo.get("skus") or promo.get("supplier_code"))


def is_internal(promo: dict) -> bool:
    return str(promo.get("supplier_code") or "") == INTERNAL_SUPPLIER


def promo_skus(promo: dict, products: pd.DataFrame) -> list[str]:
    own = set(products.loc[products["supplier"].astype(str) == INTERNAL_SUPPLIER, "sku"].astype(str))         if "supplier" in products else set()
    if promo.get("skus"):
        return sorted(set(map(str, promo["skus"])) - own)
    p = products[products["supplier"].astype(str) == str(promo["supplier_code"])]
    if promo.get("categories"):
        p = p[p["category"].isin(promo["categories"])]
    return sorted(set(p["sku"].astype(str)) - own)


def _window(lines: pd.DataFrame, as_of, lookback_days: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    m = ((lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=int(lookback_days))) & (lines["qty"] > 0)
         & lines["sku"].notna())
    return lines.loc[m].assign(sku=lambda x: x["sku"].astype(str))


def unit_economics(w: pd.DataFrame) -> pd.DataFrame:
    gross = w["net_sales"] + w["discount_total"].fillna(0.0) if "discount_total" in w else w["net_sales"]
    g = w.assign(gross=gross).groupby("sku").agg(gross=("gross", "sum"), cogs=("cogs", "sum"), qty=("qty", "sum"),
                                                 net=("net_sales", "sum"), category=("category", "first"))
    q = g["qty"].where(g["qty"] > 0)
    return pd.DataFrame({"category": g["category"], "unit_price": g["gross"] / q, "unit_cost": g["cogs"] / q,
                         "unit_margin": (g["net"] - g["cogs"]) / q, "qty": g["qty"]})


def _funding(promo: dict, skus: pd.Index, price: pd.Series, d: float) -> pd.Series:
    f = promo.get("funding_rp_per_unit")
    if isinstance(f, dict):
        return pd.Series([float(f.get(s, 0.0)) for s in skus], index=skus)
    if f is not None:
        return pd.Series(float(f), index=skus)
    return price * d * float(promo.get("funded_share") or 0.0)


def terms(lines: pd.DataFrame, as_of, promo: dict, products: pd.DataFrame, floor: float,
          lookback_days: int = 365) -> pd.DataFrame:
    skus = promo_skus(promo, products)
    econ = unit_economics(_window(lines[lines["sku"].astype(str).isin(set(skus))], as_of, lookback_days))
    econ = econ.dropna(subset=["unit_price", "unit_cost"])
    d = float(promo["discount_pct"]) / 100
    after = econ["unit_price"] * (1 - d)
    fund = _funding(promo, econ.index, econ["unit_price"], d)
    um = after - econ["unit_cost"] + fund
    out = econ.assign(discount_pct=float(promo["discount_pct"]), funding_rp=fund, price_after=after,
                      unit_margin_after=um, margin_after=um / after.where(after > 0))
    out["ok"] = out["margin_after"] >= float(floor)
    out["funding_needed_rp"] = (float(floor) * after - (after - econ["unit_cost"]) - fund).clip(lower=0.0)
    return out


def funded_share(t: pd.DataFrame) -> float:
    ok = t[t["ok"]]
    face = (ok["unit_price"] * ok["discount_pct"] / 100 * ok["qty"]).sum()
    return float((ok["funding_rp"] * ok["qty"]).sum() / face) if face > 0 else 0.0


def assign(lines: pd.DataFrame, as_of, t: pd.DataFrame, lookback_days: int = 365,
           shrink_k: float = 3.0) -> pd.DataFrame:
    ok = t[t["ok"]]
    if ok.empty:
        return pd.DataFrame(columns=COLUMNS)
    cats = sorted(ok["category"].dropna().unique())
    w = _window(lines[lines["category"].isin(cats) & lines["account_id"].notna()], as_of, lookback_days)
    w = w.assign(account_id=w["account_id"].astype(str))
    if w.empty:
        return pd.DataFrame(columns=COLUMNS)
    days = w[["account_id", "sku", "category", "date"]].drop_duplicates().groupby(
        ["account_id", "sku", "category"]).size().rename("n").reset_index()
    spend = w.groupby(["account_id", "category"])["net_sales"].sum().reset_index()
    main = spend.sort_values(["account_id", "net_sales"], ascending=[True, False]).drop_duplicates("account_id")
    main = main.set_index("account_id")["category"]
    own = days[days["sku"].isin(set(ok.index))].sort_values(["account_id", "n", "sku"], ascending=[True, False, True])
    own = own.drop_duplicates("account_id").set_index("account_id")
    rest = main.index.difference(own.index)
    usual = days[days["account_id"].isin(set(rest))]
    usual = usual[usual["category"].to_numpy() == usual["account_id"].map(main).to_numpy()]
    usual = usual.sort_values(["account_id", "n", "sku"], ascending=[True, False, True]).drop_duplicates("account_id")
    usual = usual.set_index("account_id")
    top = ok.sort_values("qty", ascending=False).reset_index().drop_duplicates("category").set_index("category")["sku"]
    um_all = unit_economics(w)["unit_margin"]
    sw = pd.DataFrame({"sku": usual["category"].map(top), "sku_category": usual["category"], "n_sku_days": 0,
                       "source": SWITCH, "usual_sku": usual["sku"]}, index=usual.index)
    better = sw["sku"].map(ok["unit_margin_after"]).to_numpy() >= sw["usual_sku"].map(um_all).fillna(np.inf).to_numpy()
    sw["reason"] = np.where(better, "", SWITCH_LOWERS_MARGIN)
    ex = pd.DataFrame({"sku": own["sku"], "sku_category": own["category"], "n_sku_days": own["n"],
                       "source": EXISTING, "usual_sku": own["sku"], "reason": ""}, index=own.index)
    out = pd.concat([ex, sw])
    out.index.name = "account_id"
    out = out.reset_index()
    parts = []
    for c in cats:
        f, _ = category_features(lines, as_of, c, shrink_k, lookback_days)
        f = f.assign(account_id=f["account_id"].astype(str), sku_category=c)
        parts.append(f[["account_id", "sku_category", "affinity", "interval_shrunk", "days_since_last_cat",
                        "overdue_ratio"]])
    cf = pd.concat(parts).rename(columns={"days_since_last_cat": "days_since_last_sku"})
    out = out.merge(cf, on=["account_id", "sku_category"], how="left")
    return out[COLUMNS]


def override(frame: pd.DataFrame) -> pd.Series:
    return pd.Series(frame["reason"].to_numpy(object), index=frame["account_id"].astype(str).to_numpy())


def margin_table(t: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"margin": t.loc[t["ok"], "margin_after"]})
