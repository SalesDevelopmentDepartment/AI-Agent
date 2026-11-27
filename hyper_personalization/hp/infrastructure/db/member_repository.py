from __future__ import annotations

import csv
import io

import pandas as pd


EXTRACT_SQL = """
SELECT RLICM_CARD_NO          AS member_id,
       ORG_CD                 AS store_code,
       RLICM_NAME             AS cust_name,
       RLICM_MOBILE_NO        AS mobile_no,
       RLICM_EMAIL_ID         AS email_id,
       CAST(RLICM_DOB AS date) AS birthday_date,
       RLICM_STATUS           AS member_status,
       CAST(CARD_TIER_ID AS varchar(20)) AS card_tier_id,
       CARD_TIER_NAME         AS card_tier_name,
       CASE WHEN CAST(MOBILE_APP_ACTIVATED AS varchar(5)) = '1' THEN 1 ELSE 0 END AS mobile_app_activated,
       MOBILE_APP_ACTIVATED_AT AS mobile_app_activated_at,
       LATEST_POINT           AS latest_point,
       CREATED_AT             AS source_created_at,
       UPDATED_AT             AS source_updated_at
FROM dbo.RXL_LOYALID_CUSTOMER_MST
"""


STAGE_COLS = ["member_id", "store_code", "cust_name", "mobile_no", "email_id", "birthday_date", "member_status",
              "card_tier_id", "card_tier_name", "mobile_app_activated", "mobile_app_activated_at", "latest_point",
              "source_created_at", "source_updated_at"]


PII_COLS = ["cust_name", "email_id", "birthday_date"]


def extract(mssql_con, include_pii: bool = True) -> pd.DataFrame:
    cur = mssql_con.cursor()
    cur.execute(EXTRACT_SQL)
    cols = [d[0] for d in cur.description]
    df = pd.DataFrame.from_records(cur.fetchall(), columns=cols)
    df["mobile_app_activated"] = df["mobile_app_activated"].astype(int).astype(bool)
    if not include_pii:
        for c in PII_COLS:
            df[c] = None
    return df[STAGE_COLS]


def copy_to_stage(pg_con, df: pd.DataFrame, table: str = "ml_stg.hp_stg_member_src") -> int:
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=False, quoting=csv.QUOTE_MINIMAL, na_rep="\\N", date_format="%Y-%m-%d %H:%M:%S")
    buf.seek(0)
    with pg_con.cursor() as cur:
        cur.execute(f"TRUNCATE {table}")
        cur.copy_expert(f"COPY {table} ({', '.join(STAGE_COLS)}) FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf)
    return len(df)


class MssqlMemberSource:
    def __init__(self, connection):
        self.connection = connection

    def extract(self, include_pii: bool = True) -> pd.DataFrame:
        return extract(self.connection, include_pii=include_pii)


class PostgresMemberSink:
    def __init__(self, connection, stage_table: str = "ml_stg.hp_stg_member_src",
                 refresh_proc: str = "public.sp_refresh_dim_member"):
        self.connection, self.stage_table, self.refresh_proc = connection, stage_table, refresh_proc

    def load(self, members: pd.DataFrame, full_load: bool = True) -> list[str]:
        copy_to_stage(self.connection, members, self.stage_table)
        before = len(self.connection.notices)
        with self.connection.cursor() as cur:
            cur.execute(f"CALL {self.refresh_proc}(%s)", (full_load,))
        self.connection.commit()
        return [s.strip() for s in self.connection.notices[before:]]
