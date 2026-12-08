from __future__ import annotations

import numpy as np
import pandas as pd

from hp.application import ppi_service
from hp.domain.preference import sku_choice
from hp.domain.substitute import pairs as sbs

RESULT_FILE = "substitute_backtest.json"
REPORT_FILE = "management__substitute_backtest.md"
ALT_FILE = "app_team__substitutes_RESTRICTED.csv"
DEFAULTS = {"k": 3, "lookback_days": 365, "favourite_days": 180, "max_skus": 200, "min_both": 5,
            "same_brand_boost": 0.5}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("substitute") or {})}


def unavailable_skus(inventory, skus: list[str], as_of) -> set:
    if inventory is None or not skus:
        return set()
    day = pd.Timestamp(as_of) - pd.Timedelta(days=1)
    inv = inventory.daily(skus, day, pd.Timestamp(as_of))
    if inv is None or inv.empty:
        return set()
    stock = inv.groupby("sku")["on_hand"].sum()
    return set(stock[stock <= 0].index.astype(str))


def _profile(lines, products, as_of, p: dict | None):
    pp = ppi_service.frame(lines, products, as_of, p)
    return sku_choice.Profile(lines, products, as_of, pp) if pp is not None else None


def recommend(lines: pd.DataFrame, as_of, r: dict, inventory=None, products=None, ppi: dict | None = None) -> pd.DataFrame:
    pairs = sbs.substitute_pairs(lines, as_of, int(r["lookback_days"]), int(r["max_skus"]), int(r["min_both"]))
    pairs = sbs.brand_boost(pairs, products, float(r["same_brand_boost"]))
    fav = sbs.favourite_skus(lines, as_of, int(r["favourite_days"]))
    gone = unavailable_skus(inventory, sorted(pairs["substitute"].astype(str).unique()), as_of)
    prof = _profile(lines, products, as_of, ppi) if ppi and ppi.get("use") else None
    if prof is None:
        return sbs.alternatives(fav, pairs, int(r["k"]), gone)
    wide = sbs.alternatives(fav, pairs, int(r["k"]) * 3, gone)
    return sku_choice.rerank_alternatives(wide, prof, int(r["k"]))


def with_names(alts: pd.DataFrame, products: pd.DataFrame | None) -> pd.DataFrame:
    if alts.empty or products is None or "name" not in products:
        return alts
    name = products.set_index(products["sku"].astype(str))["name"]
    return alts.assign(sku_name=alts["sku"].astype(str).map(name), substitute_name=alts["substitute"].astype(str).map(name))


def _hits(alts: pd.DataFrame, switch: pd.DataFrame) -> float:
    alt = alts.groupby(["account_id", "category"])["substitute"].agg(set)
    h = [s in alt.get((a, c), set()) for a, c, s in switch.itertuples(index=False)]
    return float(sum(h) / len(h))


def backtest(lines: pd.DataFrame, as_of, r: dict, horizon_days: int = 56, products=None, ppi: dict | None = None) -> dict:
    t = pd.Timestamp(as_of) - pd.Timedelta(days=horizon_days)
    k = int(r["k"])
    pairs = sbs.substitute_pairs(lines, t, int(r["lookback_days"]), int(r["max_skus"]), int(r["min_both"]))
    fav = sbs.favourite_skus(lines, t, int(r["favourite_days"]))
    alts = sbs.alternatives(fav, pairs, k)
    hist = lines[(lines["ts"] < t) & lines["account_id"].notna() & (lines["qty"] > 0)]
    popular = (hist.groupby(["category", "sku"])["account_id"].nunique().reset_index(name="n")
               .sort_values(["category", "n"], ascending=[True, False]))
    fut = lines[(lines["ts"] >= t) & (lines["ts"] < pd.Timestamp(as_of)) & lines["account_id"].notna() & (lines["qty"] > 0)]
    known = fav.groupby(["account_id", "category"])["sku"].agg(set)
    bought = fut[["account_id", "category", "sku"]].drop_duplicates()
    bought = bought[bought.set_index(["account_id", "category"]).index.isin(known.index)]
    switch = bought[[s not in known[(a, c)] for a, c, s in bought[["account_id", "category", "sku"]].itertuples(index=False)]]
    if switch.empty:
        return {"available": False, "as_of": str(t.date())}
    alt = alts.groupby(["account_id", "category"])["substitute"].agg(set)
    hits, base = [], []
    for a, c, s in switch.itertuples(index=False):
        hits.append(s in alt.get((a, c), set()))
        mine = known[(a, c)]
        top = [x for x in popular.loc[popular["category"] == c, "sku"] if x not in mine][:k]
        base.append(s in top)
    prof = _profile(lines, products, t, ppi) if ppi and ppi.get("enabled") and products is not None else None
    ppi_res = {"available": False}
    if prof is not None:
        mine = sku_choice.rerank_alternatives(sbs.alternatives(fav, pairs, k * 3), prof, k)
        mine = mine.groupby(["account_id", "category"])["substitute"].agg(set)
        hp_ = [s in mine.get((a, c), set()) for a, c, s in switch.itertuples(index=False)]
        ppi_res = sku_choice.paired(np.array(hp_), np.array(hits))
    return {"available": True, "as_of": str(t.date()), "horizon_days": horizon_days, "k": k, "ppi": ppi_res,
            "switch_events": int(len(switch)), "hit_rate": float(sum(hits) / len(hits)),
            "popular_hit_rate": float(sum(base) / len(base)), "pairs": int(len(pairs)),
            "brand_hit_rate": _hits(sbs.alternatives(fav, sbs.brand_boost(pairs, products, float(r["same_brand_boost"])), k),
                                    switch) if products is not None and "brand" in products.columns else None}


def report(res: dict) -> str:
    if not res.get("available"):
        return "# Backtest substitusi (SBS)\n\nData belum cukup untuk backtest.\n"
    return "\n".join([
        "# Backtest substitusi (SBS)", "",
        f"Pasangan pengganti dihitung dari data sebelum {res['as_of']} ({res['pairs']:,} pasangan). Selama "
        f"{res['horizon_days']} hari berikutnya ada {res['switch_events']:,} kejadian member membeli SKU baru di "
        "kategori SKU favoritnya.", "",
        f"| Rekomendasi {res['k']} alternatif | Tepat |", "|---|---|",
        f"| Pasangan pengganti (SBS) | {res['hit_rate']:.1%} |",
        f"| SKU terpopuler di kategori | {res['popular_hit_rate']:.1%} |"]
        + ([f"| Pasangan pengganti dengan preferensi merek yang sama | {res['brand_hit_rate']:.1%} |"]
           if res.get("brand_hit_rate") is not None else [])
        + ([f"| Pasangan pengganti diurutkan preferensi (PPI) | {res['ppi']['hit_ppi']:.1%} |", "",
            f"Urutan PPI {'dipakai' if res['ppi']['passes'] else 'belum dipakai'}: beda {res['ppi']['diff']:+.1%} "
            f"(CI {res['ppi']['ci'][0]:+.1%} s.d. {res['ppi']['ci'][1]:+.1%}); dipakai otomatis bila batas bawah CI > 0."]
           if (res.get("ppi") or {}).get("available") else []) + ["",
        "Uji di App (alternatif saat SKU habis vs tanpa rekomendasi) menunggu data stok harian yang andal dan integrasi "
        "App."]) + "\n"
