from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.planning.rules import margin_after_discount
from hp.domain.targeting import policy

CATEGORY = "sku_personal"
LABEL = "SKU personal"
UNIT = "sku"
MIN_SKU_DAYS = 3
MIN_OVERDUE_RATIO = 1.0
NOT_OVERDUE = "favorite_sku_not_overdue"
NO_FAVORITE = "no_favorite_sku"
STORE_LACKS = "home_store_lacks_favorite_sku"
MARGIN_FLOOR = "favorite_sku_margin_floor"
COLUMNS = ["account_id", "sku", "sku_category", "n_sku_days", "affinity", "interval_shrunk", "days_since_last_sku",
           "overdue_ratio"]


def is_sku(cfg: dict) -> bool:
    return not cfg.get("program") and (cfg.get("offer") or {}).get("unit") == UNIT


def is_pooled(category) -> bool:
    return category == CATEGORY


def _window(lines: pd.DataFrame, as_of, lookback_days: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    m = ((lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days)) & (lines["qty"] > 0)
         & lines["account_id"].notna() & lines["sku"].notna())
    return lines.loc[m, ["account_id", "sku", "category", "date", "net_sales", "contribution", "qty", "store_id",
                         "txn_id", "ts"]]


def favorite(lines: pd.DataFrame, as_of, lookback_days: int = 365, shrink_k: float = 3.0) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    w = _window(lines, as_of, lookback_days)
    if w.empty:
        return pd.DataFrame(columns=COLUMNS)
    w = w.assign(account_id=w["account_id"].astype(str), sku=w["sku"].astype(str))
    days = w[["account_id", "sku", "date"]].drop_duplicates()
    count = days.groupby(["account_id", "sku"]).size().rename("n_sku_days").reset_index()
    fav = (count.sort_values(["account_id", "n_sku_days", "sku"], ascending=[True, False, True])
           .drop_duplicates("account_id"))
    d = days.merge(fav[["account_id", "sku"]], on=["account_id", "sku"]).sort_values(["account_id", "date"])
    d["gap"] = d.groupby("account_id")["date"].diff().dt.days
    ind = d.groupby("account_id")["gap"].agg(["median", "count"])
    usable = ind.loc[ind["count"] >= 2, "median"]
    prior = float(usable.median()) if len(usable) else 14.0
    trips = days.groupby("account_id")["date"].nunique()
    cat = w.drop_duplicates("sku").set_index("sku")["category"]
    out = fav.set_index("account_id")
    m = ind["count"].reindex(out.index).fillna(0.0)
    med = ind["median"].reindex(out.index).fillna(prior)
    out["interval_shrunk"] = (m * med + shrink_k * prior) / (m + shrink_k)
    last = d.groupby("account_id")["date"].max().reindex(out.index)
    out["days_since_last_sku"] = (as_of.normalize() - pd.to_datetime(last)).dt.days
    out["overdue_ratio"] = out["days_since_last_sku"] / out["interval_shrunk"]
    out["affinity"] = (out["n_sku_days"] / trips.reindex(out.index)).clip(0, 1).fillna(0.0)
    out["sku_category"] = out["sku"].map(cat)
    return out.reset_index()[COLUMNS]


def economics(lines: pd.DataFrame, as_of, skus, lookback_days: int = 365) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    keep = set(map(str, skus))
    m = (lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days)) & (lines["qty"] > 0)
    w = lines.loc[m, ["sku", "net_sales", "contribution", "qty"]]
    w = w[w["sku"].astype(str).isin(keep)].assign(sku=lambda x: x["sku"].astype(str))
    g = w.groupby("sku")[["net_sales", "contribution", "qty"]].sum()
    sales = g["net_sales"].where(g["net_sales"] > 0)
    return pd.DataFrame({"margin": g["contribution"] / sales, "unit_price": sales / g["qty"].where(g["qty"] > 0)})


def eligibility(accounts: pd.DataFrame, acct_feats: pd.DataFrame, store_sku: pd.DataFrame, fav: pd.DataFrame,
                econ: pd.DataFrame, cfg: dict, override: pd.Series | None = None) -> pd.DataFrame:
    elig = policy.eligibility(accounts, acct_feats, store_sku, store_sku["sku"].astype(str).unique().tolist(), cfg)
    ids = elig["account_id"].astype(str)
    f = fav.set_index(fav["account_id"].astype(str)).reindex(ids)
    home = accounts.set_index(accounts["account_id"].astype(str))["home_store_id"].astype(str).reindex(ids)
    carried = set(zip(store_sku["store_id"].astype(str), store_sku["sku"].astype(str)))
    in_store = np.array([(h, s) in carried for h, s in zip(home.to_numpy(), f["sku"].astype(str).to_numpy())])
    margin = f["sku"].map(econ["margin"]).astype(float)
    d = float(cfg.get("discount_pct") or 0.0)
    floor = float(cfg.get("min_margin_after_discount", 0.0))
    keeps = margin.notna() & (margin_after_discount(margin.fillna(0.0), d) >= floor)
    rules = [(NO_FAVORITE, f["n_sku_days"].fillna(0).to_numpy() >= int(cfg.get("min_sku_days", MIN_SKU_DAYS))),
             (NOT_OVERDUE, f["overdue_ratio"].fillna(0).to_numpy() >= float(cfg.get("min_overdue_ratio",
                                                                                    MIN_OVERDUE_RATIO))),
             (STORE_LACKS, in_store), (MARGIN_FLOOR, keeps.to_numpy())]
    if override is not None:
        rules = [x for x in rules if x[0] != NOT_OVERDUE]
    reason = elig["ineligible_reason"].copy()
    for name, ok in rules:
        reason = reason.where((reason != "") | pd.Series(ok, index=reason.index).astype(bool), name)
    if override is not None:
        o = ids.map(override).fillna(NO_FAVORITE).to_numpy(object)
        hit = (reason.to_numpy(object) == "") & (o != "")
        reason[hit] = o[hit]
    elig["eligible"] = reason == ""
    elig["ineligible_reason"] = reason
    return elig


def score_frame(fav: pd.DataFrame) -> pd.DataFrame:
    return fav[["account_id", "sku", "sku_category", "affinity", "overdue_ratio", "interval_shrunk"]].assign(
        account_id=lambda x: x["account_id"].astype(str))


def pair_lines(lines: pd.DataFrame, pairs: pd.DataFrame, start, end) -> pd.DataFrame:
    m = (lines["ts"] >= pd.Timestamp(start)) & (lines["ts"] < pd.Timestamp(end)) & lines["account_id"].notna()
    w = lines.loc[m]
    p = pairs[["account_id", "sku"]].astype(str).drop_duplicates()
    key = w["account_id"].astype(str) + "|" + w["sku"].astype(str)
    return w[key.isin(set(p["account_id"] + "|" + p["sku"]))]
