from __future__ import annotations

import pandas as pd

from hp.domain.demand import forecast as fc

RESULT_FILE = "demand_backtest.json"
REPORT_FILE = "management__demand_forecast.md"
FORECAST_FILE = "purchasing__demand_forecast.csv"
SKU_FORECAST_FILE = "purchasing__sku_demand_forecast.csv"
LABELS = {"seasonal_naive": "Minggu yang sama tahun lalu", "moving_average": "Rata-rata 4 minggu",
          "ridge_lag": "Regresi lag (1, 2, 4, 52 minggu)",
          "ridge_holiday": "Regresi lag + efek libur (Ramadan, Lebaran, akhir tahun)",
          "gbm": "Gradient boosting gabungan semua deret (lag, minggu, libur)"}


def top_skus(lines: pd.DataFrame, as_of, n: int = 50) -> list[str]:
    w = lines[(lines["ts"] < pd.Timestamp(as_of)) & (lines["ts"] >= pd.Timestamp(as_of) - pd.Timedelta(days=91))
              & (lines["qty"] > 0)]
    return w.groupby("sku")["qty"].sum().nlargest(n).index.astype(str).tolist()


def run(lines: pd.DataFrame, as_of, horizon_weeks: int = 4, backtest_weeks: int = 8,
        n_skus: int = 50) -> tuple[dict, pd.DataFrame]:
    df = fc.weekly(lines, as_of)
    res = fc.backtest(df, horizon=backtest_weeks)
    if not res.get("available"):
        return res, pd.DataFrame()
    out = fc.forecast(df, res["best"], horizon=horizon_weeks)
    res.update({"as_of": str(pd.Timestamp(as_of).date()), "forecast_weeks": horizon_weeks, "rows": int(len(out))})
    skus = top_skus(lines, as_of, n_skus)
    sdf = fc.weekly(lines[lines["sku"].astype(str).isin(skus)], as_of, keys=("sku",))
    sres = fc.backtest(sdf, keys=("sku",), horizon=backtest_weeks)
    if sres.get("available"):
        res["sku"] = sres
        res["sku_forecast"] = fc.forecast(sdf, sres["best"], keys=("sku",), horizon=horizon_weeks)
    return res, out


def _sku_section(res: dict) -> list[str]:
    s = res.get("sku")
    if not s:
        return []
    rows = [f"| {LABELS[m]} | {v:.1%} |" for m, v in sorted(s["wape"].items(), key=lambda x: x[1])]
    return [f"Tingkat SKU: {s['series']} SKU terlaris (seluruh jaringan), backtest yang sama:", "",
            "| Metode | WAPE |", "|---|---|", *rows, "",
            f"Metode terbaik **{LABELS[s['best']]}** dipakai untuk `{SKU_FORECAST_FILE}`.", ""]


def report(res: dict) -> str:
    if not res.get("available"):
        return "# Sinyal permintaan (PUR)\n\nData belum cukup untuk backtest forecast.\n"
    rows = [f"| {LABELS[m]} | {v:.1%} |" for m, v in sorted(res["wape"].items(), key=lambda x: x[1])]
    return "\n".join([
        "# Sinyal permintaan (PUR)", "",
        f"Forecast unit per kategori × toko × minggu, {res['series']:,} deret. Backtest {res['horizon_weeks']} minggu "
        "terakhir (WAPE, makin kecil makin baik):", "",
        "| Metode | WAPE |", "|---|---|", *rows, "",
        f"Metode terbaik **{LABELS[res['best']]}** dipakai untuk forecast {res['forecast_weeks']} minggu ke depan "
        f"(`{FORECAST_FILE}`).", "", *_sku_section(res),
        "Forecast ini sinyal agregat untuk Purchasing, bukan kebutuhan per pelanggan. Perbandingan dengan metode forecast "
        "yang dipakai Purchasing saat ini menunggu data pembanding dari tim Purchasing."]) + "\n"
