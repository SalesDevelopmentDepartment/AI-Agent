from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.simulation import sku_members
from hp.domain.winback.policy import category_lines, is_all

LOOKBACK_DAYS = 365
PRIOR_DAYS = 30


def _ratio(num: pd.Series, den: pd.Series, fallback: float, lo: float, hi: float) -> pd.Series:
    r = (num / den.where(den > 0)).clip(lo, hi)
    return r.fillna(fallback)


def baseline(lines: pd.DataFrame, ids: pd.Index, category: str, valid_from, valid_days: int) -> pd.DataFrame:
    vf = pd.Timestamp(valid_from)
    win = lines[(lines["ts"] >= vf - pd.Timedelta(days=LOOKBACK_DAYS)) & (lines["ts"] < vf)]
    cat_all = category_lines(win, category)
    cat_all = cat_all[cat_all["qty"] > 0]
    hist = win[win["account_id"].isin(ids)]
    cat = category_lines(hist, category)
    cat = cat[cat["qty"] > 0]
    n_days = cat.groupby("account_id")["date"].nunique().reindex(ids, fill_value=0).astype(float)
    lam_pop = float(n_days.sum()) / max(len(ids), 1) / LOOKBACK_DAYS
    lam = (n_days + lam_pop * PRIOR_DAYS) / (LOOKBACK_DAYS + PRIOR_DAYS)
    cat_sales = float(cat_all["net_sales"].sum())
    unit_price = cat_sales / float(cat_all["qty"].sum()) if len(cat_all) else 0.0
    margin = float(cat_all["contribution"].sum()) / cat_sales if cat_sales > 0 else 0.0
    cat_trip = cat.groupby(["account_id", "txn_id"])["net_sales"].sum()
    all_trip = cat_all.groupby("txn_id")["net_sales"].sum()
    ticket_pop = float(all_trip.median()) if len(all_trip) else unit_price
    ticket = cat_trip.groupby(level=0).median().reindex(ids).fillna(ticket_pop)
    trips = hist.groupby(["account_id", "txn_id"])[["net_sales", "contribution"]].sum()
    per = trips.groupby(level=0).agg(trip_net=("net_sales", "mean"), net=("net_sales", "sum"),
                                     contrib=("contribution", "sum")).reindex(ids)
    margin_pop = float(per["contrib"].sum() / per["net"].sum()) if per["net"].sum() > 0 else 0.0
    ticket = ticket.clip(lower=0)
    return pd.DataFrame({
        "p0": 1 - np.exp(-lam.to_numpy() * valid_days), "ticket": ticket.to_numpy(),
        "unit_price": ticket.to_numpy() if is_all(category) else unit_price, "margin": margin,
        "trip_net": per["trip_net"].fillna(ticket_pop).clip(lower=0).to_numpy(),
        "trip_margin": _ratio(per["contrib"], per["net"], margin_pop, 0.0, 0.6).to_numpy(),
    }, index=ids)


def real_purchase(lines: pd.DataFrame, ids: pd.Index, category: str, valid_from, valid_to, as_of) -> pd.DataFrame:
    vf, end = pd.Timestamp(valid_from), min(pd.Timestamp(valid_to) + pd.Timedelta(days=1), pd.Timestamp(as_of))
    w = category_lines(lines[(lines["ts"] >= vf) & (lines["ts"] < end)], category)
    w = w[w["qty"] > 0]
    w = w[w["account_id"].isin(ids)]
    trips = w.groupby(["account_id", "txn_id"]).agg(ts=("ts", "min"), store_id=("store_id", "first"),
                                                     value=("net_sales", "sum"), qty=("qty", "sum")).reset_index()
    first = trips.sort_values("ts").drop_duplicates("account_id").set_index("account_id").reindex(ids)
    return pd.DataFrame({"real_buy": first["ts"].notna().to_numpy(), "real_ts": first["ts"].to_numpy(),
                         "real_store": first["store_id"].to_numpy(), "real_value": first["value"].to_numpy(),
                         "real_unit_price": (first["value"] if is_all(category) else
                                             first["value"] / first["qty"].where(first["qty"] > 0)).to_numpy()},
                        index=ids)


def voucher_frame(pay: pd.DataFrame, lines: pd.DataFrame, as_of) -> pd.DataFrame:
    parts = []
    personal = pay["sku"].fillna("").astype(str).ne("").to_numpy() if "sku" in pay else np.zeros(len(pay), bool)
    for (vf, vt), g in pay[personal].groupby(["valid_from", "valid_to"], sort=False):
        parts.append(sku_members.frame(g, lines, vf, vt, as_of))
    pay = pay[~personal]
    for (category, vf, vt), g in pay.groupby(["category", "valid_from", "valid_to"], sort=False):
        days = (pd.Timestamp(vt) - pd.Timestamp(vf)).days + 1
        ids = pd.Index(g["account_id"].astype(str).unique())
        prof = baseline(lines, ids, category, vf, days).join(real_purchase(lines, ids, category, vf, vt, as_of))
        f = g.assign(account_id=g["account_id"].astype(str)).join(prof, on="account_id")
        parts.append(f.assign(valid_days=days))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
