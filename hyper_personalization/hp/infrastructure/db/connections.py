from __future__ import annotations

import os


def _env(name: str) -> str:
    v = os.environ.get(name)
    if not v:
        raise RuntimeError(f"Environment variable {name} belum di-set.")
    return v


def mssql_connect():
    import pyodbc
    cs = (f"DRIVER={{ODBC Driver 18 for SQL Server}};SERVER={_env('HP_MSSQL_HOST')};DATABASE={_env('HP_MSSQL_DB')};"
          f"UID={_env('HP_MSSQL_USER')};PWD={_env('HP_MSSQL_PASS')};Encrypt=yes;TrustServerCertificate=yes;"
          f"ApplicationIntent=ReadOnly;APP=hp-engine")
    con = pyodbc.connect(cs, timeout=15, readonly=True)
    con.execute("SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED")
    return con


def pg_connect(readonly: bool = False):
    import psycopg2
    con = psycopg2.connect(host=_env("HP_PG_HOST"), dbname=_env("HP_PG_DB"), user=_env("HP_PG_USER"),
                           password=_env("HP_PG_PASS"), port=int(os.environ.get("HP_PG_PORT", "5432")),
                           connect_timeout=15, application_name="hp-engine")
    if readonly:
        con.set_session(readonly=True)
    return con
