from __future__ import annotations

import numpy as np
import pandas as pd

TRUTH_FILE = "simulation__truth_RESTRICTED.csv"
PROGRAMS = {"promotion": "PRM", "winback": "WBK", "complement": "CMP", "discovery": "DSC", "bundle": "BND",
            "replenishment": "RPL", "loyalty": "LOY", "supplier": "SUP",
            "availability": "AVR"}
COLUMNS = ["program", "code", "experiment_id", "cohort", "voucher_id", "account_id", "category", "arm", "benefit",
           "channel", "discount_pct", "valid_from", "valid_to", "contacts_window", "delivered", "viewed", "view_ts",
           "redeemed", "incremental", "subsidized", "event_ts", "opted_out", "complaint", "optout_ts",
           "discount_rp", "points_cost_rp", "channel_cost_rp", "supplier_funding_rp", "inc_sales_rp",
           "inc_contribution_rp", "true_net_rp"]


def _col(v: pd.DataFrame, name: str, default) -> np.ndarray:
    return v[name].to_numpy() if name in v else np.full(len(v), default, dtype=object)


def channel_cost(channels: np.ndarray, delivered: np.ndarray, costs: dict) -> np.ndarray:
    unit = np.array([float((costs.get(str(c)) or {}).get("cost_rp") or 0.0) for c in channels], dtype=float)
    return np.where(np.asarray(delivered, dtype=bool), unit, 0.0)


def funding(v: pd.DataFrame, discount_rp: np.ndarray) -> np.ndarray:
    share = pd.to_numeric(pd.Series(_col(v, "funded_share", 0.0)), errors="coerce").fillna(0.0).clip(0, 1)
    return np.asarray(discount_rp, dtype=float) * share.to_numpy(float)


def build(v: pd.DataFrame, o: pd.DataFrame, costs: dict) -> pd.DataFrame:
    if v.empty:
        return pd.DataFrame(columns=COLUMNS)
    v, o = v.reset_index(drop=True), o.reset_index(drop=True)
    disc = o["discount_rp"].to_numpy(float)
    points = pd.Series(_col(v, "benefit", "")).astype(str).eq("points").to_numpy()
    fund = funding(v, disc)
    chan = channel_cost(_col(v, "channel", "in_app_offer"), o["delivered"].to_numpy(bool), costs)
    inc_sales = o["inc_ticket"].to_numpy(float) + o["inc_trip_net"].to_numpy(float) - o["pull_net"].to_numpy(float)
    program = _col(v, "program", "promotion").astype(str)
    out = pd.DataFrame({
        "program": program, "code": [PROGRAMS.get(p, p.upper()[:3]) for p in program],
        "experiment_id": v["experiment_id"].astype(str), "cohort": _col(v, "cohort", 1),
        "voucher_id": o["voucher_id"].astype(str), "account_id": o["account_id"].astype(str),
        "category": v["category"].astype(str), "arm": _col(v, "arm", "voucher"), "benefit": _col(v, "benefit", "discount"),
        "channel": _col(v, "channel", "in_app_offer"), "discount_pct": v["discount_pct"].astype(float),
        "valid_from": pd.to_datetime(v["valid_from"]), "valid_to": pd.to_datetime(v["valid_to"]),
        "contacts_window": o["contacts_window"] if "contacts_window" in o else 0,
        "delivered": o["delivered"], "viewed": o["viewed"],
        "view_ts": o["view_ts"] if "view_ts" in o else pd.NaT,
        "redeemed": o["redeemed"], "incremental": o["incremental"], "subsidized": o["subsidized"],
        "event_ts": o["event_ts"], "opted_out": o["opted_out"] if "opted_out" in o else False,
        "complaint": o["complaint"] if "complaint" in o else False,
        "optout_ts": o["optout_ts"] if "optout_ts" in o else pd.NaT,
        "discount_rp": np.where(points, 0.0, disc), "points_cost_rp": np.where(points, disc, 0.0),
        "channel_cost_rp": chan, "supplier_funding_rp": fund, "inc_sales_rp": inc_sales,
        "inc_contribution_rp": o["contribution_delta"].to_numpy(float) + disc,
    })
    out["true_net_rp"] = o["contribution_delta"].to_numpy(float) + fund - chan
    return out[COLUMNS]


def realized(t: pd.DataFrame, as_of) -> pd.DataFrame:
    if t.empty:
        return t
    cut = pd.Timestamp(as_of)
    done = pd.to_datetime(t["event_ts"]).notna() & (pd.to_datetime(t["event_ts"]) < cut)
    t = t.copy()
    money = ["discount_rp", "points_cost_rp", "supplier_funding_rp", "inc_sales_rp", "inc_contribution_rp"]
    for c in money:
        t[c] = t[c].where(done, 0.0)
    for c in ("redeemed", "incremental", "subsidized"):
        t[c] = t[c].astype(bool) & done
    sent = pd.to_datetime(t["valid_from"]) < cut
    t["channel_cost_rp"] = t["channel_cost_rp"].where(sent, 0.0)
    t["delivered"] = t["delivered"].astype(bool) & sent
    vts = pd.to_datetime(t["view_ts"])
    t["viewed"] = t["viewed"].astype(bool) & (vts.isna() | (vts < cut)) & sent
    ots = pd.to_datetime(t["optout_ts"])
    t["opted_out"] = t["opted_out"].astype(bool) & ots.notna() & (ots < cut)
    t["complaint"] = t["complaint"].astype(bool) & t["opted_out"]
    t["true_net_rp"] = (t["inc_contribution_rp"] - t["discount_rp"] - t["points_cost_rp"] + t["supplier_funding_rp"]
                        - t["channel_cost_rp"])
    return t[sent]
