from __future__ import annotations

import pandas as pd

from hp.domain.recommendation.backtest import backtest

RESULT_FILE = "bia_backtest.json"
REPORT_FILE = "data_science__bia_backtest.md"


def _pct(v: float) -> str:
    return f"{v * 100:.1f}%"


def run(lines: pd.DataFrame, as_of) -> dict:
    return backtest(lines, as_of)


def summary_lines(r: dict) -> list[str]:
    if not r.get("available"):
        return [f"- Backtest tidak dapat dijalankan: {r.get('reason')}."]
    h, rc = r["hit_rate"], r["recall"]
    verdict = ("Buy It Again personal **mengalahkan** rekomendasi populer" if r["beats_popular"]
               else "Buy It Again personal **belum terbukti** lebih baik dari rekomendasi populer")
    lines = [f"- {verdict}: hit rate@{r['k']} {_pct(h['personal'])} vs {_pct(h['popular'])}, selisih "
             f"{_pct(h['diff'])} (CI 95% {_pct(h['ci'][0])} s.d. {_pct(h['ci'][1])}).",
             f"- Recall@{r['k']}: {_pct(rc['personal'])} vs {_pct(rc['popular'])}, selisih {_pct(rc['diff'])} "
             f"(CI 95% {_pct(rc['ci'][0])} s.d. {_pct(rc['ci'][1])}).",
             f"- Horizon {r['horizon_days']} hari setelah setiap titik potong; {h['n_accounts']:,} member, "
             f"{h['n']:,} pasangan member-periode di periode uji.",
             f"- Half-life recency dipilih mesin: {r['half_life_days']} hari, dari periode tuning "
             f"{r['tuning_cutoffs'][0]} s.d. {r['tuning_cutoffs'][-1]}; diuji pada periode setelahnya "
             f"({r['test_cutoffs'][0]} s.d. {r['test_cutoffs'][-1]}) tanpa melihat hasil uji.",
             "- CI dihitung dengan SE yang dikelompokkan per member karena member yang sama muncul di beberapa periode.",
             "- Metrik ini mengukur ketepatan prediksi beli ulang, bukan dampak incremental. Dampaknya diukur lewat eksperimen.",
             "", "| Titik potong | Member | Hit personal | Hit populer |", "|---|---|---|---|"]
    lines += [f"| {f['cutoff']} | {f['n_accounts']:,} | {_pct(f['hit_personal'])} | {_pct(f['hit_popular'])} |"
              for f in r["per_fold"]]
    return lines


def report(r: dict) -> str:
    return "\n".join(["# Backtest Buy It Again vs rekomendasi populer", ""] + summary_lines(r)) + "\n"
