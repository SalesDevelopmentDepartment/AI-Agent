from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.insight import merch_store

PROGRAM = "availability"
CATEGORY = "pemulihan_stok"
UNIT = "sku"
SOURCE = "avr"
SAME_BRAND, OTHER_BRAND = "merek sama", "merek lain"
FAV_IN_STOCK = "favorite_in_stock"
NO_SUBSTITUTE = "no_substitute_known"
NO_STOCK_DATA = "stock_data_missing"
REASONS = [FAV_IN_STOCK, NO_SUBSTITUTE, NO_STOCK_DATA]
OPTION_COLUMNS = ["account_id", "source", "anchor_category", "sku_category", "rank", "sku", "affinity", "segment",
                  "anchor_sku"]
DEFAULTS = {"favorites": 3, "min_fav_days": 3, "favourite_days": 180, "k": 5, "lookback_days": 365, "max_skus": 200,
            "min_both": 5, "same_brand_boost": 0.5, "min_due_ratio": 0.5, "max_due_ratio": 1.5, "max_stock_age_days": 2,
            "min_at_risk": 50, "max_store_out_share": 0.5}


def is_avr(cfg: dict) -> bool:
    return cfg.get("program") == PROGRAM and (cfg.get("offer") or {}).get("unit") == UNIT


def rules(cfg: dict) -> dict:
    return {**DEFAULTS, **(cfg.get("availability") or {})}


def segment(same_brand: bool) -> str:
    return f"{SOURCE}|{SAME_BRAND if same_brand else OTHER_BRAND}"


def at_risk(fav: pd.DataFrame, accounts: pd.DataFrame, stockout: pd.DataFrame, min_days: int) -> pd.DataFrame:
    cols = ["account_id", "sku", "category", "days", "rank", "home"]
    if fav.empty or stockout is None or stockout.empty:
        return pd.DataFrame(columns=cols)
    home = accounts.set_index(accounts["account_id"].astype(str))["home_store_id"].astype(str)
    f = fav[fav["days"] >= int(min_days)].assign(account_id=lambda x: x["account_id"].astype(str),
                                                   sku=lambda x: x["sku"].astype(str))
    f = f.assign(home=f["account_id"].map(home))
    out = pd.MultiIndex.from_arrays([stockout["store_id"].astype(str), stockout["sku"].astype(str)])
    hit = pd.MultiIndex.from_arrays([f["home"].astype(str), f["sku"]]).isin(out)
    return f.loc[hit & f["home"].notna(), cols].reset_index(drop=True)


def odd_stores(store_sku: pd.DataFrame, stockout: pd.DataFrame | None, max_share: float) -> list[str]:
    if stockout is None or stockout.empty:
        return []
    return sorted(merch_store.odd_store_shares(store_sku, stockout, max_share).index)


def options(risk: pd.DataFrame, pairs: pd.DataFrame, k: int, brands: pd.Series | None = None) -> pd.DataFrame:
    if risk.empty or pairs.empty:
        return pd.DataFrame(columns=OPTION_COLUMNS)
    p = pairs.assign(sku=pairs["sku"].astype(str), substitute=pairs["substitute"].astype(str))
    p = p.sort_values(["sku", "score"], ascending=[True, False]).groupby("sku").head(int(k))
    m = risk.merge(p[["sku", "substitute", "score"]], on="sku")
    if m.empty:
        return pd.DataFrame(columns=OPTION_COLUMNS)
    m = m.sort_values(["account_id", "rank", "score"], ascending=[True, True, False])
    m = m.drop_duplicates(["account_id", "substitute"])
    top = float(m["score"].quantile(0.95)) or 1.0
    same = (np.zeros(len(m), dtype=bool) if brands is None else
            (m["sku"].map(brands) == m["substitute"].map(brands)).fillna(False).to_numpy(bool))
    out = pd.DataFrame({"account_id": m["account_id"].to_numpy(), "source": SOURCE,
                        "anchor_category": m["category"].to_numpy(), "sku_category": m["category"].to_numpy(),
                        "sku": m["substitute"].to_numpy(), "affinity": (m["score"] / top).clip(0, 1).to_numpy(),
                        "segment": [segment(s) for s in same], "anchor_sku": m["sku"].to_numpy()})
    out["rank"] = out.groupby("account_id").cumcount()
    return out[OPTION_COLUMNS]


def failed(fav: pd.DataFrame, risk: pd.DataFrame, opts: pd.DataFrame, has_stock_data: bool) -> pd.Series:
    ids = pd.Index(fav["account_id"].astype(str).unique())
    if not has_stock_data:
        return pd.Series(NO_STOCK_DATA, index=ids, dtype=object)
    reason = pd.Series(FAV_IN_STOCK, index=ids, dtype=object)
    reason[reason.index.isin(set(risk["account_id"].astype(str)))] = NO_SUBSTITUTE
    return reason.drop(opts["account_id"].astype(str).unique(), errors="ignore")


def summary(fav: pd.DataFrame, risk: pd.DataFrame, chosen: pd.DataFrame) -> dict:
    members = int(fav["account_id"].nunique()) if len(fav) else 0
    hit = int(risk["account_id"].nunique()) if len(risk) else 0
    return {"members_with_favorites": members, "members_favorite_out": hit,
            "share_favorite_out": hit / members if members else 0.0,
            "members_with_substitute": int(chosen["account_id"].nunique()) if len(chosen) else 0,
            "same_brand_share": float((chosen["segment"] == segment(True)).mean()) if len(chosen) else 0.0}
