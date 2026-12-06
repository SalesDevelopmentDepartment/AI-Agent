from __future__ import annotations

import numpy as np
import pandas as pd

LOOKBACK_DAYS = 365
PRIOR_DAYS = 30


def _ratio(num: pd.Series, den: pd.Series, fallback: float, lo: float, hi: float) -> pd.Series:
    r = (num / den.where(den > 0)).clip(lo, hi)
    return r.fillna(fallback)


def _pairs(ids: pd.Index, skus: pd.Series) -> pd.DataFrame:
    return pd.DataFrame({"account_id": ids.astype(str), "sku": skus.reindex(ids).astype(str).to_numpy()})


def _pair_rows(w: pd.DataFrame, pairs: pd.DataFrame) -> pd.DataFrame:
    w = w.assign(account_id=w["account_id"].astype(str), sku=w["sku"].astype(str))
    return w.merge(pairs, on=["account_id", "sku"])


def baseline(lines: pd.DataFrame, ids: pd.Index, skus: pd.Series, valid_from, valid_days: int) -> pd.DataFrame:
    vf = pd.Timestamp(valid_from)
    ids = pd.Index(ids.astype(str))
    pairs = _pairs(ids, skus)
    win = lines[(lines["ts"] >= vf - pd.Timedelta(days=LOOKBACK_DAYS)) & (lines["ts"] < vf) & (lines["qty"] > 0)]
    sku_all = win[win["sku"].astype(str).isin(set(pairs["sku"]))].assign(sku=lambda x: x["sku"].astype(str))
    g = sku_all.groupby("sku")[["net_sales", "contribution", "qty"]].sum()
    unit_price = (g["net_sales"] / g["qty"].where(g["qty"] > 0)).fillna(0.0)
    margin = (g["contribution"] / g["net_sales"].where(g["net_sales"] > 0)).fillna(0.0)
    sku_ticket = sku_all.groupby(["sku", "txn_id"])["net_sales"].sum().groupby(level=0).median()
    mine = _pair_rows(win[win["account_id"].notna()], pairs)
    n_days = mine.groupby("account_id")["date"].nunique().reindex(ids, fill_value=0).astype(float)
    lam_pop = float(n_days.sum()) / max(len(ids), 1) / LOOKBACK_DAYS
    lam = (n_days + lam_pop * PRIOR_DAYS) / (LOOKBACK_DAYS + PRIOR_DAYS)
    sku_of = pairs.set_index("account_id")["sku"]
    ticket = mine.groupby(["account_id", "txn_id"])["net_sales"].sum().groupby(level=0).median().reindex(ids)
    ticket = ticket.fillna(sku_of.map(sku_ticket)).fillna(sku_of.map(unit_price)).clip(lower=0)
    hist = win[win["account_id"].astype(str).isin(set(ids))].assign(account_id=lambda x: x["account_id"].astype(str))
    trips = hist.groupby(["account_id", "txn_id"])[["net_sales", "contribution"]].sum()
    per = trips.groupby(level=0).agg(trip_net=("net_sales", "mean"), net=("net_sales", "sum"),
                                     contrib=("contribution", "sum")).reindex(ids)
    margin_pop = float(per["contrib"].sum() / per["net"].sum()) if per["net"].sum() > 0 else 0.0
    return pd.DataFrame({
        "p0": 1 - np.exp(-lam.to_numpy() * valid_days), "ticket": ticket.to_numpy(),
        "unit_price": sku_of.map(unit_price).fillna(ticket).to_numpy(float),
        "margin": sku_of.map(margin).fillna(margin_pop).to_numpy(float),
        "trip_net": per["trip_net"].fillna(ticket).clip(lower=0).to_numpy(),
        "trip_margin": _ratio(per["contrib"], per["net"], margin_pop, 0.0, 0.6).to_numpy(),
    }, index=ids)


def real_purchase(lines: pd.DataFrame, ids: pd.Index, skus: pd.Series, valid_from, valid_to, as_of) -> pd.DataFrame:
    vf, end = pd.Timestamp(valid_from), min(pd.Timestamp(valid_to) + pd.Timedelta(days=1), pd.Timestamp(as_of))
    ids = pd.Index(ids.astype(str))
    w = lines[(lines["ts"] >= vf) & (lines["ts"] < end) & (lines["qty"] > 0) & lines["account_id"].notna()]
    w = _pair_rows(w, _pairs(ids, skus))
    trips = w.groupby(["account_id", "txn_id"]).agg(ts=("ts", "min"), store_id=("store_id", "first"),
                                                     value=("net_sales", "sum"), qty=("qty", "sum")).reset_index()
    first = trips.sort_values("ts").drop_duplicates("account_id").set_index("account_id").reindex(ids)
    return pd.DataFrame({"real_buy": first["ts"].notna().to_numpy(), "real_ts": first["ts"].to_numpy(),
                         "real_store": first["store_id"].to_numpy(), "real_value": first["value"].to_numpy(),
                         "real_unit_price": (first["value"] / first["qty"].where(first["qty"] > 0)).to_numpy()},
                        index=ids)


def frame(g: pd.DataFrame, lines: pd.DataFrame, vf, vt, as_of) -> pd.DataFrame:
    days = (pd.Timestamp(vt) - pd.Timestamp(vf)).days + 1
    g = g.assign(account_id=g["account_id"].astype(str), sku=g["sku"].astype(str))
    ids = pd.Index(g["account_id"].unique())
    skus = g.drop_duplicates("account_id").set_index("account_id")["sku"]
    prof = baseline(lines, ids, skus, vf, days).join(real_purchase(lines, ids, skus, vf, vt, as_of))
    return g.join(prof, on="account_id").assign(valid_days=days)
