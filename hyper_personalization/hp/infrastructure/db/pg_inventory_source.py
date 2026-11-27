from __future__ import annotations

import pandas as pd

from hp.infrastructure.db.connections import pg_connect

INVENTORY_SQL = """
SELECT s.store_code AS store_id, i.item_code AS sku, to_date(f.date_key::text, 'YYYYMMDD') AS date,
       f.soh AS on_hand
FROM core.fact_inventory_daily f
JOIN core.dim_store s ON s.store_id = f.store_id
JOIN core.dim_item i ON i.item_id = f.item_id
WHERE i.item_code = ANY(%(skus)s)
  AND f.date_key BETWEEN %(k_from)s AND %(k_to)s
"""


class PgInventorySource:
    def __init__(self, connect=None):
        self.connect = connect or (lambda: pg_connect(readonly=True))

    def daily(self, skus: list[str], start, end) -> pd.DataFrame:
        if not skus:
            return pd.DataFrame(columns=["store_id", "sku", "date", "on_hand"])
        params = {"skus": list(skus), "k_from": int(pd.Timestamp(start).strftime("%Y%m%d")),
                  "k_to": int((pd.Timestamp(end) - pd.Timedelta(days=1)).strftime("%Y%m%d"))}
        con = self.connect()
        try:
            with con.cursor() as cur:
                cur.execute(INVENTORY_SQL, params)
                rows = cur.fetchall()
        finally:
            con.close()
        df = pd.DataFrame.from_records(rows, columns=["store_id", "sku", "date", "on_hand"])
        df["on_hand"] = pd.to_numeric(df["on_hand"], errors="coerce").fillna(0.0)
        return df
