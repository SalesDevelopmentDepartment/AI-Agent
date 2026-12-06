from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.winback.policy import ALL_CATEGORY

OTHER_CATEGORY = "SIMULASI_LAINNYA"
PULL_OFFSET_DAYS = 14


def _frame(o: pd.DataFrame, kind: str, ts, store, category, sku, qty, net, cogs, disc, fund=0.0) -> pd.DataFrame:
    n = len(o)
    net = np.asarray(net, dtype=float)
    cogs = np.asarray(cogs, dtype=float)
    ts = pd.to_datetime(pd.Series(np.asarray(ts)))
    fund = np.broadcast_to(np.asarray(fund, dtype=float), (n,)).copy()
    return pd.DataFrame({
        "txn_id": ("SIM|" + kind + "|" + o["voucher_id"].astype(str)).to_numpy(), "ts": ts.to_numpy(),
        "store_id": np.asarray(store, dtype=object), "account_id": pd.array(o["account_id"].astype(str), dtype="string"),
        "sku": np.broadcast_to(np.asarray(sku, dtype=object), (n,)).copy(), "qty": np.broadcast_to(np.asarray(qty, dtype=float), (n,)).copy(),
        "net_sales": net, "discount_total": np.broadcast_to(np.asarray(disc, dtype=float), (n,)).copy(),
        "supplier_funding": fund, "cogs": cogs, "category": np.asarray(category, dtype=object),
        "cogs_imputed": False, "contribution": net - cogs + fund, "date": ts.dt.normalize().to_numpy(),
        "identified": True, "simulated": True})


def _share(v: pd.DataFrame) -> np.ndarray:
    if "funded_share" not in v:
        return np.zeros(len(v))
    return pd.to_numeric(v["funded_share"], errors="coerce").fillna(0.0).clip(0, 1).to_numpy(float)


def build(v: pd.DataFrame, o: pd.DataFrame, home: pd.Series | None, as_of) -> pd.DataFrame:
    o = o.reset_index(drop=True)
    v = v.reset_index(drop=True)
    share = _share(v)
    v = v.assign(category=v["category"].replace(ALL_CATEGORY, OTHER_CATEGORY))
    home_store = (o["account_id"].astype(str).map(home) if home is not None else pd.Series(index=o.index, dtype=object))
    home_store = home_store.fillna("SIM").to_numpy(dtype=object)
    parts = []
    s = o["subsidized"].to_numpy(bool)
    if s.any():
        d = o.loc[s, "discount_rp"].to_numpy(float)
        parts.append(_frame(o[s], "voucher", o.loc[s, "event_ts"] + pd.Timedelta(seconds=1),
                            v.loc[s, "real_store"].fillna("SIM"), v.loc[s, "category"], "SIM-VOUCHER", 0.0,
                            -d, np.zeros(len(d)), d, d * share[s]))
    i = o["incremental"].to_numpy(bool)
    if i.any():
        vi, oi = v[i], o[i]
        ticket, margin, disc = oi["inc_ticket"].to_numpy(float), vi["margin"].to_numpy(float), oi["discount_rp"].to_numpy(float)
        units = np.maximum(np.round(ticket / vi["unit_price"].where(vi["unit_price"] > 0, ticket).to_numpy(float)), 1)
        sku = (vi["sku"].fillna("").astype(str).replace("", "SIM-KATEGORI").to_numpy(object) if "sku" in vi
               else "SIM-KATEGORI")
        parts.append(_frame(oi, "beli", oi["event_ts"], home_store[i], vi["category"], sku, units,
                            ticket - disc, ticket * (1 - margin), disc, disc * share[i]))
        trip = oi["inc_trip_net"].to_numpy(float) > 0
        if trip.any():
            tn, tc = oi.loc[trip, "inc_trip_net"].to_numpy(float), oi.loc[trip, "inc_trip_contrib"].to_numpy(float)
            parts.append(_frame(oi[trip], "trip", oi.loc[trip, "event_ts"], home_store[i][trip], OTHER_CATEGORY,
                                "SIM-TRIP", 1.0, tn, tn - tc, 0.0))
        pull = oi["pull_net"].to_numpy(float) > 0
        if pull.any():
            pn = oi.loc[pull, "pull_net"].to_numpy(float)
            ts = pd.to_datetime(vi.loc[pull, "valid_to"]) + pd.Timedelta(days=PULL_OFFSET_DAYS, hours=12)
            parts.append(_frame(oi[pull], "tarik", ts, home_store[i][pull], vi.loc[pull, "category"], "SIM-TARIK", 0.0,
                                -pn, -pn * (1 - vi.loc[pull, "margin"].to_numpy(float)), 0.0))
    if not parts:
        return pd.DataFrame()
    out = pd.concat(parts, ignore_index=True)
    return out[out["ts"] < pd.Timestamp(as_of)].reset_index(drop=True)
