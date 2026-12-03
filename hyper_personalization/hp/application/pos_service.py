from __future__ import annotations

import pandas as pd

from hp.domain.instore.receipt import message

PAYLOAD = "app_team__offer_payload_RESTRICTED.csv"
POS_FILE = "pos__active_offers_RESTRICTED.csv"
COLUMNS = ["account_id", "voucher_id", "experiment_id", "category", "discount_pct", "benefit", "bundle_with",
           "max_discount_rp", "valid_from", "valid_to", "source", "receipt_message"]


def active_offers(storages: dict, as_of) -> pd.DataFrame:
    day = pd.Timestamp(as_of).normalize()
    parts = []
    for name, storage in storages.items():
        state = storage.load_state() or {}
        for book in state.get("contacts", []):
            try:
                pay = storage.read_frame(book["run"], PAYLOAD, dtype={"account_id": "string", "voucher_id": "string"})
            except FileNotFoundError:
                continue
            live = pay[(pd.to_datetime(pay["valid_from"]) <= day) & (pd.to_datetime(pay["valid_to"]) >= day)]
            if not live.empty:
                parts.append(live.assign(source=name))
    if not parts:
        return pd.DataFrame(columns=COLUMNS)
    out = pd.concat(parts, ignore_index=True).drop_duplicates("voucher_id")
    for c in COLUMNS:
        if c not in out:
            out[c] = None
    out["receipt_message"] = out.apply(message, axis=1)
    return out.sort_values(["account_id", "valid_to"])[COLUMNS].reset_index(drop=True)
