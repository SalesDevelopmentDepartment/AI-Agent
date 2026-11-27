from __future__ import annotations

import pandas as pd

from hp.domain.customer.features import account_features, category_features
from hp.domain.shared.calendar import ramadans_fully_covered


def compute_metrics(raw_lines: pd.DataFrame, prepared: pd.DataFrame, prep_info: dict,
                    accounts: pd.DataFrame, as_of, offer_category: str, eligibility_df: pd.DataFrame) -> dict:
    as_of = pd.Timestamp(as_of)
    raw = raw_lines.copy()
    raw["ts"] = pd.to_datetime(raw["ts"])
    t_min, t_max = raw["ts"].min(), raw["ts"].max()
    months = ((t_max.year - t_min.year) * 12 + (t_max.month - t_min.month)
              + (t_max.day - t_min.day + 1) / t_max.days_in_month)
    txn = raw.groupby("txn_id").agg(ident=("account_id", lambda s: s.notna().any()), sales=("net_sales", "sum"))
    pos = raw["net_sales"] > 0

    acct = account_features(prepared, as_of)
    active12 = set(acct.loc[acct["trips_365"] > 0, "account_id"])
    a = accounts.copy()
    a["active_12m"] = a["account_id"].isin(active12)
    catf, _ = category_features(prepared, as_of, offer_category)
    buyers = set(catf.loc[catf["n_cat_purchase_days"] > 0, "account_id"])

    funnel = [
        ("Total loyalty accounts", len(a)),
        ("Aktif bertransaksi 12 bulan", int(a["active_12m"].sum())),
        ("+ marketing consent", int((a["active_12m"] & a["marketing_consent"]).sum())),
        ("+ app aktif", int((a["active_12m"] & a["marketing_consent"] & a["app_active"]).sum())),
        ("+ push opt-in & token valid", int((a["active_12m"] & a["marketing_consent"] & a["app_active"]
                                             & a["push_opt_in"] & a["valid_device_token"]).sum())),
        (f"Pembeli kategori '{offer_category}' (histori)", int(a["account_id"].isin(buyers).sum())),
        ("Eligible pilot (semua aturan eligibility)", int(eligibility_df["eligible"].sum())),
    ]
    return {
        "as_of": str(as_of.date()),
        "history": {"start": str(t_min.date()), "end": str(t_max.date()), "months": round(months, 1),
                    "ramadan_periods_fully_covered": ramadans_fully_covered(t_min, t_max)},
        "identity": {"share_txn_identified": float(txn["ident"].mean()),
                     "share_sales_identified": float(txn.loc[txn["ident"], "sales"].sum() / txn["sales"].sum())},
        "cogs": {"share_lines_with_cogs": float(raw["cogs"].notna().mean()),
                 "share_sales_with_cogs": float(raw.loc[pos & raw["cogs"].notna(), "net_sales"].sum()
                                                / raw.loc[pos, "net_sales"].sum()),
                 "share_sales_cogs_imputed": prep_info["share_sales_cogs_imputed"]},
        "supplier_funding": {"share_lines_nonzero": float((raw["supplier_funding"].fillna(0) != 0).mean())},
        "quality": {"duplicate_line_share": prep_info["n_duplicate_lines_removed"] / max(prep_info["n_lines_raw"], 1),
                    "return_line_share": float((raw["qty"] < 0).mean()),
                    "unknown_sku_line_share": prep_info["share_lines_unknown_sku"]},
        "reach_funnel": funnel,
        "reachable_eligible_accounts": funnel[-1][1],
    }


GATES = [
    ("Histori transaksi (bulan)", lambda m: m["history"]["months"], ">=", "min_history_months", "warn"),
    ("Periode Ramadan tercakup penuh", lambda m: m["history"]["ramadan_periods_fully_covered"], ">=", "min_ramadan_periods", "warn"),
    ("Coverage identitas (porsi sales)", lambda m: m["identity"]["share_sales_identified"], ">=", "min_identity_coverage_sales", "blocker"),
    ("COGS tersedia (porsi sales)", lambda m: m["cogs"]["share_sales_with_cogs"], ">=", "min_cogs_coverage_sales", "blocker"),
    ("Duplikasi line", lambda m: m["quality"]["duplicate_line_share"], "<=", "max_duplicate_line_share", "warn"),
    ("Account eligible terjangkau", lambda m: m["reachable_eligible_accounts"], ">=", "min_reachable_eligible_accounts", "blocker"),
]


def evaluate_gates(metrics: dict, thresholds: dict) -> list[dict]:
    out = []
    for name, get, op, key, sev in GATES:
        v, th = get(metrics), thresholds.get(key)
        if th is None:
            status = "TBD"
        else:
            ok = v >= th if op == ">=" else v <= th
            status = "PASS" if ok else ("FAIL" if sev == "blocker" else "WARN")
        out.append({"gate": name, "value": v, "rule": f"{op} {th}", "severity": sev, "status": status})
    return out
