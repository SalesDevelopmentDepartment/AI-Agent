from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.journey import ranking

RESULT_FILE = "journey_backtest.json"
REPORT_FILE = "management__journey_backtest.md"
RANKING_FILE = "app_team__home_ranking_RESTRICTED.csv"


def rules(gov: dict) -> dict:
    return {**ranking.DEFAULTS, **(gov.get("journey") or {})}


def home_ranking(lines: pd.DataFrame, as_of, r: dict) -> pd.DataFrame:
    return ranking.rank(ranking.scores(lines, as_of, r), int(r["k"]))


def backtest(lines: pd.DataFrame, as_of, r: dict, horizon_days: int = 28) -> dict:
    t = pd.Timestamp(as_of) - pd.Timedelta(days=horizon_days)
    k = int(r["k"])
    personal = home_ranking(lines, t, r)
    pop = ranking.popular(lines, t, int(r["lookback_days"]), k)
    fut = lines[(lines["ts"] >= t) & (lines["ts"] < pd.Timestamp(as_of)) & lines["account_id"].notna()
                & lines["category"].notna()]
    truth = fut.groupby("account_id")["category"].agg(set)
    ranked = personal.groupby("account_id")["category"].agg(list)
    ids = truth.index.intersection(ranked.index)
    if not len(ids):
        return {"available": False, "as_of": str(t.date())}
    p = np.array([ranking.ndcg(ranked[i], truth[i], k) for i in ids])
    b = np.array([ranking.ndcg(pop, truth[i], k) for i in ids])
    d = p - b
    se = float(np.nanstd(d, ddof=1) / np.sqrt(np.isfinite(d).sum()))
    return {"available": True, "as_of": str(t.date()), "horizon_days": horizon_days, "k": k, "members": int(len(ids)),
            f"ndcg@{k}_personal": float(np.nanmean(p)), f"ndcg@{k}_popular": float(np.nanmean(b)),
            "lift": float(np.nanmean(d)), "lift_ci": [float(np.nanmean(d)) - 1.96 * se, float(np.nanmean(d)) + 1.96 * se],
            "popular": pop}


def report(res: dict) -> str:
    if not res.get("available"):
        return "# Backtest urutan beranda (JRN)\n\nData belum cukup untuk backtest.\n"
    k = res["k"]
    better = res["lift_ci"][0] > 0
    return "\n".join([
        "# Backtest urutan beranda (JRN)", "",
        f"Urutan kategori dibuat dari data sebelum {res['as_of']}, lalu dicek terhadap kategori yang benar-benar dibeli "
        f"{res['horizon_days']} hari sesudahnya oleh {res['members']:,} member.", "",
        f"| Urutan | NDCG@{k} |", "|---|---|",
        f"| Personal (porsi belanja terbaru + discovery) | {res[f'ndcg@{k}_personal']:.3f} |",
        f"| Populer (sama untuk semua member) | {res[f'ndcg@{k}_popular']:.3f} |", "",
        f"Selisih {res['lift']:+.3f} (95%: {res['lift_ci'][0]:+.3f} s.d. {res['lift_ci'][1]:+.3f}). "
        + ("Urutan personal lebih tepat dari urutan populer." if better else
           "Urutan personal belum terbukti lebih tepat dari urutan populer."), "",
        "Backtest ini memakai transaksi sebagai pengganti event sesi App. Uji A/B tampilan personal vs umum baru dapat "
        "dijalankan setelah App mencatat event sesi."]) + "\n"
