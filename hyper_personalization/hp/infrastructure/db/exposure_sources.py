from __future__ import annotations

import pandas as pd

from hp.infrastructure.db.connections import mssql_connect, pg_connect

REDEMPTION_SQL = """
SELECT im.member_id AS account_id, to_date(f.date_key::text, 'YYYYMMDD') AS date,
       sum(f.qty_sold) AS units, sum(f.promo_disc_amount) AS discount
FROM core.fact_sales f
JOIN ml_stg.hp_identity_map im ON im.source_card_no = trim(f.card_no) AND im.member_id IS NOT NULL
WHERE f.promo_id = ANY(%(promo_ids)s)
  AND f.date_key BETWEEN %(k_from)s AND %(k_to)s
GROUP BY 1, 2
"""

EVENTS_SQL = """
SELECT account_pid, voucher_id, event_type, event_ts
FROM ml_stg.hp_offer_exposure
WHERE experiment_id = %(exp)s AND event_ts >= %(start)s AND event_ts < %(end)s
  AND event_type IN ('delivered', 'viewed', 'redeemed')
"""

DELIVERY_SQL = """
SELECT VOUCHER_CODE, MAX(CAST(STATUS AS int)) AS ok, COUNT(*) AS attempts
FROM RXL_LOYALTY_SYNC_VOUCHER_LOG
WHERE TYPE = 'PROD' AND VOUCHER_CODE IN ({marks})
GROUP BY VOUCHER_CODE
"""


def _key(ts) -> int:
    return int(pd.Timestamp(ts).strftime("%Y%m%d"))


class PgRedemptionSource:
    def __init__(self, activation: dict, connect=None):
        self.activation = activation.get("experiments", {})
        self.connect = connect or (lambda: pg_connect(readonly=True))

    def redemptions(self, experiment_id: str, start, end) -> pd.DataFrame | None:
        promo_ids = [int(p) for p in self.activation.get(experiment_id, {}).get("promo_ids", [])]
        if not promo_ids:
            return None
        params = {"promo_ids": promo_ids, "k_from": _key(start), "k_to": _key(pd.Timestamp(end) - pd.Timedelta(days=1))}
        con = self.connect()
        try:
            with con.cursor() as cur:
                cur.execute(REDEMPTION_SQL, params)
                rows = cur.fetchall()
        finally:
            con.close()
        return pd.DataFrame.from_records(rows, columns=["account_id", "date", "units", "discount"])


class PgExposureEventSource:
    def __init__(self, connect=None):
        self.connect = connect or (lambda: pg_connect(readonly=True))

    def events(self, experiment_id: str, start, end) -> pd.DataFrame | None:
        con = self.connect()
        try:
            with con.cursor() as cur:
                cur.execute(EVENTS_SQL, {"exp": experiment_id, "start": pd.Timestamp(start).to_pydatetime(),
                                         "end": pd.Timestamp(end).to_pydatetime()})
                rows = cur.fetchall()
        finally:
            con.close()
        return pd.DataFrame.from_records(rows, columns=["account_pid", "voucher_id", "event_type", "event_ts"])


class MssqlDeliverySource:
    CHUNK = 900

    def __init__(self, connect=None):
        self.connect = connect or mssql_connect

    def status(self, voucher_ids: list[str]) -> pd.DataFrame | None:
        ids = sorted(set(map(str, voucher_ids)))
        if not ids:
            return None
        con = self.connect()
        rows = []
        try:
            cur = con.cursor()
            for i in range(0, len(ids), self.CHUNK):
                part = ids[i:i + self.CHUNK]
                cur.execute(DELIVERY_SQL.format(marks=",".join("?" * len(part))), *part)
                rows += [tuple(r) for r in cur.fetchall()]
        finally:
            con.close()
        df = pd.DataFrame.from_records(rows, columns=["voucher_id", "ok", "attempts"])
        df["delivered"] = df["ok"].astype(int) == 1
        return df[["voucher_id", "delivered", "attempts"]]
