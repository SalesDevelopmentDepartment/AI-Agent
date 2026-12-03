from __future__ import annotations

import pandas as pd

from hp.application.engine.contact_policy import PAYLOAD
from hp.domain.experiment.randomization import pseudonymize
from hp.domain.exposure import app_events

INSERT_SQL = """
INSERT INTO ml_stg.hp_offer_exposure (experiment_id, account_pid, voucher_id, event_type, channel, event_ts,
                                      idempotency_key)
VALUES (%s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (idempotency_key) DO NOTHING
"""


def vouchers(storages, secret: bytes) -> pd.DataFrame:
    parts = []
    for st in storages:
        for b in (st.load_state() or {}).get("contacts", []):
            p = st.read_frame(b["run"], PAYLOAD, dtype={"account_id": "string"})
            parts.append(p[["voucher_id", "experiment_id", "account_id"]])
    if not parts:
        return pd.DataFrame(columns=["voucher_id", "experiment_id", "account_pid"])
    v = pd.concat(parts, ignore_index=True).drop_duplicates("voucher_id")
    v["account_pid"] = pseudonymize(v["account_id"].astype(str).to_numpy(), secret)
    return v.drop(columns=["account_id"])


def import_events(raw: pd.DataFrame, storages, secret: bytes, connect) -> dict:
    good, bad = app_events.validate(raw, vouchers(storages, secret))
    inserted = 0
    if len(good):
        con = connect()
        try:
            with con.cursor() as cur:
                for r in good.itertuples(index=False):
                    cur.execute(INSERT_SQL, (r.experiment_id, r.account_pid, r.voucher_id, r.event_type, r.channel,
                                             r.event_ts.to_pydatetime(), f"app|{r.event_key}"))
                    inserted += cur.rowcount
            con.commit()
        finally:
            con.close()
    return {"rows": int(len(raw)), "valid": int(len(good)), "inserted": int(inserted),
            "duplicates": int(len(good) - inserted), "rejected": int(len(bad)),
            "rejected_reasons": bad["reason"].value_counts().to_dict() if len(bad) else {}, "rejected_rows": bad}
