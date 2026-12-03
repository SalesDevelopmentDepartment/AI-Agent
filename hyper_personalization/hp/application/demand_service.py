from __future__ import annotations

import pandas as pd

from hp.domain.demand import forecast as fc

RESULT_FILE = "demand_backtest.json"
REPORT_FILE = "management__demand_forecast.md"
FORECAST_FILE = "purchasing__demand_forecast.csv"
LABELS = {"seasonal_naive": "Minggu yang sama tahun lalu", "moving_average": "Rata-rata 4 minggu",
          "ridge_lag": "Regresi lag (1, 2, 4, 52 minggu)"}


def run(lines: pd.DataFrame, as_of, horizon_weeks: int = 4, backtest_weeks: int = 8) -> tuple[dict, pd.DataFrame]:
    df = fc.weekly(lines, as_of)
    res = fc.backtest(df, horizon=backtest_weeks)
    if not res.get("available"):
        return res, pd.DataFrame()
    out = fc.forecast(df, res["best"], horizon=horizon_weeks)
    res.update({"as_of": str(pd.Timestamp(as_of).date()), "forecast_weeks": horizon_weeks, "rows": int(len(out))})
    return res, out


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
        f"(`{FORECAST_FILE}`).", "",
        "Forecast ini sinyal agregat untuk Purchasing, bukan kebutuhan per pelanggan. Perbandingan dengan metode forecast "
        "yang dipakai Purchasing saat ini menunggu data pembanding dari tim Purchasing."]) + "\n"
