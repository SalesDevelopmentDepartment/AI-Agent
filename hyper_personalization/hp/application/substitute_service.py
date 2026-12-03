from __future__ import annotations

import pandas as pd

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


def recommend(lines: pd.DataFrame, as_of, r: dict, inventory=None, products=None) -> pd.DataFrame:
    pairs = sbs.substitute_pairs(lines, as_of, int(r["lookback_days"]), int(r["max_skus"]), int(r["min_both"]))
    pairs = sbs.brand_boost(pairs, products, float(r["same_brand_boost"]))
    fav = sbs.favourite_skus(lines, as_of, int(r["favourite_days"]))
    gone = unavailable_skus(inventory, sorted(pairs["substitute"].astype(str).unique()), as_of)
    return sbs.alternatives(fav, pairs, int(r["k"]), gone)


def _hits(alts: pd.DataFrame, switch: pd.DataFrame) -> float:
    alt = alts.groupby(["account_id", "category"])["substitute"].agg(set)
    h = [s in alt.get((a, c), set()) for a, c, s in switch.itertuples(index=False)]
    return float(sum(h) / len(h))


def backtest(lines: pd.DataFrame, as_of, r: dict, horizon_days: int = 56, products=None) -> dict:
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
    return {"available": True, "as_of": str(t.date()), "horizon_days": horizon_days, "k": k,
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
           if res.get("brand_hit_rate") is not None else []) + ["",
        "Uji di App (alternatif saat SKU habis vs tanpa rekomendasi) menunggu data stok harian yang andal dan integrasi "
        "App."]) + "\n"
