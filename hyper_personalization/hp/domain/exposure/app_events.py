from __future__ import annotations

import pandas as pd

REQUIRED = ["voucher_id", "event_type", "event_ts", "channel", "event_key"]
ALLOWED = ("delivered", "viewed")
CHANNELS = ("in_app_offer", "push")


def validate(raw: pd.DataFrame, vouchers: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        raise ValueError(f"kolom wajib tidak ada: {', '.join(missing)}")
    df = raw[REQUIRED].copy()
    df["event_type"] = df["event_type"].astype(str).str.strip().str.lower()
    df["channel"] = df["channel"].astype(str).str.strip()
    ts = pd.to_datetime(df["event_ts"], errors="coerce", utc=True)
    v = vouchers.drop_duplicates("voucher_id").set_index("voucher_id")
    reason = pd.Series("", index=df.index, dtype=object)
    checks = [("event_type_tidak_dikenal", df["event_type"].isin(ALLOWED)),
              ("kanal_tidak_dikenal", df["channel"].isin(CHANNELS)),
              ("waktu_tidak_valid", ts.notna() & df["event_ts"].astype(str).str.contains(r"[+-]\d\d:?\d\d$|Z$", regex=True)),
              ("voucher_tidak_dikenal", df["voucher_id"].isin(v.index)),
              ("event_key_kosong", df["event_key"].astype(str).str.strip().ne("") & df["event_key"].notna())]
    for name, ok in checks:
        reason = reason.where((reason != "") | ok.to_numpy(bool), name)
    good = df[reason == ""].copy()
    good["event_ts"] = ts[reason == ""]
    good = good.drop_duplicates("event_key")
    good["experiment_id"] = good["voucher_id"].map(v["experiment_id"])
    good["account_pid"] = good["voucher_id"].map(v["account_pid"])
    rejected = df[reason != ""].assign(reason=reason[reason != ""])
    cols = ["experiment_id", "account_pid", "voucher_id", "event_type", "channel", "event_ts", "event_key"]
    return good[cols].reset_index(drop=True), rejected.reset_index(drop=True)
