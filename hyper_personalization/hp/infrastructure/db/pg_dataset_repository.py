from __future__ import annotations

import io

import numpy as np
import pandas as pd

from hp.domain.customer import home_store
from hp.domain.sales.transactions import prepare_lines

IS_APP = "coalesce(m.mobile_app_activated, false)"
BUCKET = "mod(abs(hashtext(m.member_id::text)), 1000)"
SCOPE = f"m.is_active AND ({IS_APP} OR {BUCKET} < %(non_app)s)"

ACCOUNTS_SQL = f"""
SELECT m.member_id AS account_id,
       m.member_id AS household_id,
       coalesce(p.first_txn_date, m.source_created_at::date) AS join_date,
       s.store_code AS home_store_id,
       {IS_APP} AS app_active,
       false AS push_opt_in,
       false AS valid_device_token,
       coalesce(m.marketing_consent, %(assume)s) AS marketing_consent
FROM public.dim_member m
LEFT JOIN ml_stg.hp_member_profile p ON p.member_id = m.member_id
LEFT JOIN core.dim_store s ON s.store_id = p.home_store_id
WHERE {SCOPE}
"""

LINES_SQL = f"""
SELECT f.store_id, f.bill_no, f.date_key, f.bill_time, im.member_id, i.item_code,
       f.qty_sold, f.net_value, coalesce(f.promo_disc_amount, 0) AS promo_disc, f.wac_value,
       coalesce(f.sales_online, false) AS sales_online
FROM core.fact_sales f
JOIN ml_stg.hp_identity_map im ON im.source_card_no = trim(f.card_no) AND im.member_id IS NOT NULL
JOIN public.dim_member m ON m.member_id = im.member_id AND {SCOPE}
JOIN core.dim_item i ON i.item_id = f.item_id
WHERE f.date_key BETWEEN %(k_from)s AND %(k_to)s
"""

TRAIN_LINES_SQL = f"""
SELECT f.store_id, f.bill_no, f.date_key, f.bill_time, im.member_id, i.item_code,
       f.qty_sold, f.net_value, coalesce(f.promo_disc_amount, 0) AS promo_disc, f.wac_value,
       coalesce(f.sales_online, false) AS sales_online
FROM core.fact_sales f
JOIN ml_stg.hp_identity_map im ON im.source_card_no = trim(f.card_no) AND im.member_id IS NOT NULL
JOIN public.dim_member m ON m.member_id = im.member_id AND m.is_active AND NOT {IS_APP}
JOIN core.dim_item i ON i.item_id = f.item_id
WHERE f.date_key BETWEEN %(k_train_from)s AND %(k_to)s
  AND {BUCKET} >= %(non_app)s AND {BUCKET} < %(permille)s
"""

PRODUCTS_SQL = """
SELECT item_code AS sku, coalesce(nullif(department_name, ''), dept_code, 'UNKNOWN') AS category,
       brand_name AS brand, division, supplier_code AS supplier, source_type, weight, item_name AS name
FROM core.dim_item
"""

STORE_SKU_SQL = """
SELECT s.store_code AS store_id, i.item_code AS sku
FROM core.fact_inventory_daily f
JOIN core.dim_store s ON s.store_id = f.store_id
JOIN core.dim_item i ON i.item_id = f.item_id
WHERE f.date_key = (SELECT max(date_key) FROM core.fact_inventory_daily
                    WHERE date_key BETWEEN %(k_inv_from)s AND %(k_inv_to)s)
  AND f.soh > 0
"""

STOCKOUT_SQL = """
SELECT s.store_code AS store_id, i.item_code AS sku, f.date_key
FROM core.fact_inventory_daily f
JOIN core.dim_store s ON s.store_id = f.store_id
JOIN core.dim_item i ON i.item_id = f.item_id
WHERE f.date_key = (SELECT max(date_key) FROM core.fact_inventory_daily
                    WHERE date_key BETWEEN %(k_inv_from)s AND %(k_inv_to)s)
  AND f.soh <= 0
"""

QUALITY_SQL = """
SELECT sum(abs(f.net_value)) FILTER (WHERE coalesce(f.wac_value, 0) = 0) / nullif(sum(abs(f.net_value)), 0),
       sum(f.net_value) FILTER (WHERE im.member_id IS NOT NULL AND f.net_value > 0)
         / nullif(sum(f.net_value) FILTER (WHERE f.net_value > 0), 0),
       count(*)
FROM core.fact_sales f
LEFT JOIN ml_stg.hp_identity_map im ON im.source_card_no = trim(f.card_no)
WHERE f.date_key BETWEEN %(k_q_from)s AND %(k_to)s
"""


def _key(ts: pd.Timestamp) -> int:
    return int(ts.strftime("%Y%m%d"))


def _copy_frame(con, sql: str, params: dict) -> pd.DataFrame:
    with con.cursor() as cur:
        query = cur.mogrify(sql, params).decode()
        buf = io.StringIO()
        cur.copy_expert(f"COPY ({query}) TO STDOUT WITH (FORMAT csv, HEADER true)", buf)
    buf.seek(0)
    return pd.read_csv(buf, dtype=str, keep_default_na=False, na_values=[""])


def _query_frame(con, sql: str, params: dict) -> pd.DataFrame:
    with con.cursor() as cur:
        cur.execute(sql, params)
        cols = [d[0] for d in cur.description]
        return pd.DataFrame.from_records(cur.fetchall(), columns=cols)


def _lines(raw: pd.DataFrame, store_map: dict) -> pd.DataFrame:
    lines = pd.DataFrame({
        "txn_id": raw["store_id"] + "|" + raw["bill_no"] + "|" + raw["date_key"],
        "ts": pd.to_datetime(raw["date_key"], format="%Y%m%d")
              + pd.to_timedelta(raw["bill_time"].fillna("00:00:00")),
        "store_id": raw["store_id"].map(store_map),
        "account_id": raw["member_id"].astype("string"),
        "sku": raw["item_code"],
        "qty": raw["qty_sold"].astype(float),
        "net_sales": raw["net_value"].astype(float),
        "discount_total": raw["promo_disc"].astype(float),
        "supplier_funding": 0.0,
        "cogs": raw["wac_value"].astype(float),
        "online": raw["sales_online"].astype(str).str.lower().isin(["t", "true", "1"]) if "sales_online" in raw else False,
    })
    lines.loc[(lines["cogs"].fillna(0) == 0) & (lines["net_sales"] != 0), "cogs"] = np.nan
    return lines


def population(non_app_permille: int) -> str:
    return "app_members" if non_app_permille <= 0 else "all_members" if non_app_permille >= 1000 else "members_sample"


def load_engine_dataset(con, as_of, lookback_days: int = 540, assume_app_consent: bool = False,
                        train_permille: int = 0, non_app_permille: int = 1000) -> tuple[dict, pd.DataFrame, dict]:
    as_of = pd.Timestamp(as_of).normalize()
    non_app = max(0, min(1000, int(non_app_permille)))
    params = {"k_from": _key(as_of - pd.Timedelta(days=lookback_days)), "k_to": _key(as_of - pd.Timedelta(days=1)),
              "k_inv_from": _key(as_of - pd.Timedelta(days=14)), "k_inv_to": _key(as_of), "k_q_from": _key(as_of - pd.Timedelta(days=365)),
              "assume": bool(assume_app_consent), "non_app": non_app}
    accounts = _query_frame(con, ACCOUNTS_SQL, params)
    for c in ("app_active", "push_opt_in", "valid_device_token", "marketing_consent"):
        accounts[c] = accounts[c].astype(bool)
    accounts["account_id"] = accounts["account_id"].astype("string")
    accounts["household_id"] = accounts["household_id"].astype("string")
    stores = _query_frame(con, "SELECT store_id, store_code, region, store_type, is_active FROM core.dim_store", {})
    store_map = dict(zip(stores["store_id"].astype(str), stores["store_code"].astype(str)))
    products = _query_frame(con, PRODUCTS_SQL, {})
    store_sku = _copy_frame(con, STORE_SKU_SQL, params)
    out = _copy_frame(con, STOCKOUT_SQL, params)
    stock_date = pd.to_datetime(out["date_key"].iloc[0], format="%Y%m%d") if len(out) else None
    lines = _lines(_copy_frame(con, LINES_SQL, params), store_map)
    closed = stores.loc[stores["is_active"].eq(False), "store_code"].astype(str)
    accounts, moved = home_store.reassign(accounts, lines, closed, as_of)
    with con.cursor() as cur:
        cur.execute(QUALITY_SQL, params)
        cogs_missing, ident, n_total = cur.fetchone()
    prepared, info = prepare_lines(lines, products)
    info.update({"share_sales_cogs_imputed": float(cogs_missing or 0.0), "identity_share_sales": float(ident or 0.0),
                 "n_lines_all_customers_365d": int(n_total), "population": population(non_app),
                 "non_app_permille": non_app, "n_members_app": int(accounts["app_active"].sum()),
                 "n_members_non_app": int((~accounts["app_active"]).sum()),
                 "assume_app_consent": bool(assume_app_consent), "home_store_reassigned": moved})
    ds = {"accounts": accounts, "products": products, "store_sku": store_sku, "lines": lines,
          "stockout": out[["store_id", "sku"]], "stock_date": stock_date,
          "stores": pd.DataFrame({"store_id": stores["store_code"].astype(str), "region": stores["region"],
                                  "store_type": stores["store_type"]})}
    if int(train_permille) > non_app:
        extra = _copy_frame(con, TRAIN_LINES_SQL, {**params, "permille": int(train_permille),
                                                   "k_train_from": _key(as_of - pd.Timedelta(days=lookback_days))})
        ds["train_lines"], _ = prepare_lines(_lines(extra, store_map), products)
        info["n_train_members_non_app"] = int(ds["train_lines"]["account_id"].nunique())
    return ds, prepared, info


STOCKOUT_HISTORY_SQL = """
SELECT s.store_code AS store_id, i.item_code AS sku, f.date_key
FROM core.fact_inventory_daily f
JOIN core.dim_store s ON s.store_id = f.store_id
JOIN core.dim_item i ON i.item_id = f.item_id
WHERE f.date_key = ANY(%(keys)s) AND f.soh <= 0
"""


def load_stockout_history(con, dates) -> pd.DataFrame:
    keys = sorted({_key(pd.Timestamp(d)) for d in dates})
    if not keys:
        return pd.DataFrame(columns=["store_id", "sku", "date"])
    raw = _copy_frame(con, STOCKOUT_HISTORY_SQL, {"keys": keys})
    return pd.DataFrame({"store_id": raw["store_id"].astype("category"), "sku": raw["sku"].astype("category"),
                         "date": pd.to_datetime(raw["date_key"], format="%Y%m%d")})
