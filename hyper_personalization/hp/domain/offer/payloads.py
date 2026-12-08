from __future__ import annotations

import hashlib

import pandas as pd


def voucher_id(exp: str, pid: str, cohort: int) -> str:
    return "V-" + hashlib.sha256(f"{exp}|{pid}|{cohort}".encode()).hexdigest()[:12].upper()


def offer_payload(recipients: pd.DataFrame, offer: dict, exp_id: str, valid_from, valid_days: int,
                  cohort: int | str) -> pd.DataFrame:
    vf = pd.Timestamp(valid_from)
    out = pd.DataFrame({
        "account_id": recipients["account_id"].to_numpy(),
        "voucher_id": [voucher_id(exp_id, p, cohort) for p in recipients["account_pid"]],
        "experiment_id": exp_id, "cohort": cohort, "category": offer["category"],
        "discount_pct": offer["discount_pct"], "max_units": offer["max_units_per_voucher"], "single_use": True,
        "channel": offer.get("channel") or "in_app_offer", "valid_from": str(vf.date()),
        "valid_to": str((vf + pd.Timedelta(days=valid_days - 1)).date()),
    })
    if "discount_pct" in recipients:
        out["discount_pct"] = recipients["discount_pct"].astype(float).to_numpy()
    if offer.get("unit") == "sku" and "sku" in recipients:
        out["sku"] = recipients["sku"].astype(str).to_numpy()
        out["category"] = recipients["sku_category"].astype(str).to_numpy()
        if "source" in recipients:
            out["source"] = recipients["source"].astype(str).to_numpy()
        if "anchor_sku" in recipients:
            out["anchor_sku"] = recipients["anchor_sku"].astype(str).to_numpy()
    if offer.get("max_discount_rp"):
        out["max_discount_rp"] = float(offer["max_discount_rp"])
    if offer.get("bundle_with"):
        out["bundle_with"] = offer["bundle_with"]
    if offer.get("benefit"):
        out["benefit"] = offer["benefit"]
    if offer.get("supplier"):
        out["supplier"] = offer["supplier"]
        out["supplier_promo_id"] = offer.get("supplier_promo_id")
        out["funded_share"] = offer.get("funded_share")
    return out


def store_stock_plan(recipients: pd.DataFrame, accounts: pd.DataFrame, lines: pd.DataFrame, category: str,
                     as_of, days: int, max_units: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    home = recipients.merge(accounts[["account_id", "home_store_id"]], on="account_id", how="left")
    v = home.groupby("home_store_id").size().rename("vouchers")
    hist = lines[(lines["category"] == category) & (lines["qty"] > 0)
                 & (lines["ts"] >= as_of - pd.Timedelta(days=56)) & (lines["ts"] < as_of)]
    base = (hist.groupby("store_id")["qty"].sum() / 56 * days).rename("baseline_units_window")
    df = pd.concat([v, base], axis=1).fillna(0.0)
    df["max_extra_units"] = df["vouchers"] * max_units
    df["required_cover_vs_baseline"] = (df["baseline_units_window"] + df["max_extra_units"]) / \
        df["baseline_units_window"].where(df["baseline_units_window"] > 0)
    df.index.name = "store_id"
    return df.reset_index()


def sku_stock_plan(pay: pd.DataFrame, accounts: pd.DataFrame, lines: pd.DataFrame, as_of, days: int,
                   max_units: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    home = accounts.set_index(accounts["account_id"].astype(str))["home_store_id"].astype(str)
    p = pay.assign(store_id=pay["account_id"].astype(str).map(home), sku=pay["sku"].astype(str))
    v = p.groupby(["store_id", "sku"]).size().rename("vouchers")
    hist = lines[(lines["qty"] > 0) & (lines["ts"] >= as_of - pd.Timedelta(days=56)) & (lines["ts"] < as_of)
                 & lines["sku"].astype(str).isin(set(p["sku"]))]
    hist = hist.assign(store_id=hist["store_id"].astype(str), sku=hist["sku"].astype(str))
    base = (hist.groupby(["store_id", "sku"])["qty"].sum() / 56 * days).rename("baseline_units_window")
    df = pd.concat([v, base.reindex(v.index)], axis=1).fillna(0.0)
    df["max_extra_units"] = df["vouchers"] * max_units
    df["required_cover_vs_baseline"] = (df["baseline_units_window"] + df["max_extra_units"]) /         df["baseline_units_window"].where(df["baseline_units_window"] > 0)
    return df.reset_index().sort_values(["store_id", "vouchers"], ascending=[True, False]).reset_index(drop=True)
