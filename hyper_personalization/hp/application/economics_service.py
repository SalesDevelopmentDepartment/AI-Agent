from __future__ import annotations

import pandas as pd

from hp.domain.experiment.estimation import stratum_effect
from hp.domain.experiment.randomization import pseudonymize
from hp.domain.sales.transactions import account_window_sum

Z95 = 1.96
ACTIVE_DAYS = 28
MEASURES = {"net_sales": "Penjualan bersih", "discount_total": "Diskon yang diterima", "contribution": "Kontribusi bersih"}


def _lines(lines: pd.DataFrame, secret: bytes) -> pd.DataFrame:
    known = lines["account_id"].notna()
    ids = lines.loc[known, "account_id"].unique()
    pid = pd.Series(pseudonymize(ids, secret), index=ids)
    cols = ["account_id", "ts"] + [c for c in MEASURES if c in lines.columns]
    lp = lines.loc[known, cols].copy()
    lp["account_pid"] = lp["account_id"].map(pid)
    if "discount_total" in lp:
        lp["discount_total"] = lp["discount_total"].fillna(0.0).abs()
    return lp


def _effect(y, x, z) -> dict:
    r = stratum_effect(y, x, z)
    r["ci"] = [r["est"] - Z95 * r["se"], r["est"] + Z95 * r["se"]]
    return r


def _active(lp: pd.DataFrame, pids, start, end) -> pd.Series:
    m = (lp["ts"] >= pd.Timestamp(start)) & (lp["ts"] < pd.Timestamp(end))
    seen = set(lp.loc[m, "account_pid"])
    return pd.Series([1.0 if p in seen else 0.0 for p in pids], index=pids)


def economics(lines: pd.DataFrame, pop: pd.DataFrame, since, as_of, secret: bytes, spend: dict | None = None) -> dict:
    since, as_of = pd.Timestamp(since), pd.Timestamp(as_of)
    pre_start = since - (as_of - since)
    lp = _lines(lines, secret)
    pids = pop["account_pid"].to_numpy()
    z = (~pop["holdout"]).astype(int).to_numpy()
    out = {"as_of": str(as_of.date()), "since": str(since.date()), "n_production": int(z.sum()),
           "n_holdout": int((1 - z).sum()), "measures": {}}
    for col, label in MEASURES.items():
        if col not in lp:
            continue
        y = account_window_sum(lp, pids, since, as_of, col=col, id_col="account_pid")
        x = account_window_sum(lp, pids, pre_start, since, col=col, id_col="account_pid")
        out["measures"][col] = {"label": label, **_effect(y.reindex(pids).to_numpy(), x.reindex(pids).to_numpy(), z)}
    a_now = _active(lp, pids, as_of - pd.Timedelta(days=ACTIVE_DAYS), as_of)
    a_pre = _active(lp, pids, since - pd.Timedelta(days=ACTIVE_DAYS), since)
    out["active_rate"] = {"label": f"Aktif {ACTIVE_DAYS} hari terakhir", "production": float(a_now[z == 1].mean()),
                          "holdout": float(a_now[z == 0].mean()),
                          **_effect(a_now.to_numpy(), a_pre.to_numpy(), z)}
    disc, contrib = out["measures"].get("discount_total"), out["measures"].get("contribution")
    out["contribution_per_discount"] = (contrib["est"] / disc["est"]
                                        if disc and contrib and disc["ci"][0] > 0 else None)
    out["spend"] = spend or {}
    return out


def _rp(v: float) -> str:
    return f"Rp{v:,.0f}".replace(",", ".")


def _n(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


def summary_lines(r: dict) -> list[str]:
    n = r["n_production"]
    lines = ["", "## Ekonomi pelanggan (produksi vs global holdout)", "",
             "| Ukuran per member | Selisih | CI 95% | Total untuk member produksi |", "|---|---|---|---|"]
    for m in r["measures"].values():
        lines.append(f"| {m['label']} | {_rp(m['est'])} | {_rp(m['ci'][0])} s.d. {_rp(m['ci'][1])} | {_rp(m['est'] * n)} |")
    a = r["active_rate"]
    lines += ["", f"- Retensi: {a['production']:.1%} member produksi aktif berbelanja dalam {ACTIVE_DAYS} hari terakhir vs "
              f"{a['holdout']:.1%} holdout; selisih setelah penyesuaian {a['est'] * 100:.1f} poin "
              f"(CI 95% {a['ci'][0] * 100:.1f} s.d. {a['ci'][1] * 100:.1f})."]
    if r["contribution_per_discount"] is not None:
        lines.append(f"- Setiap Rp1 diskon tambahan menghasilkan {_rp(r['contribution_per_discount'])} kontribusi bersih tambahan.")
    else:
        lines.append("- Diskon tambahan belum terukur berbeda dari holdout, sehingga rasio kontribusi per diskon belum dihitung.")
    s = r.get("spend") or {}
    if s:
        lines.append(f"- Voucher diterbitkan: {_n(s.get('experiment_vouchers', 0))} eksperimen dan "
                     f"{_n(s.get('production_vouchers', 0))} produksi; eksposur diskon maksimum "
                     f"{_rp(s.get('experiment_max_rp', 0) + s.get('production_max_rp', 0))}.")
    lines.append("- Diskon dan kontribusi dihitung dari transaksi POS (ITT); voucher yang benar-benar ditukar menyusul "
                 "setelah promo_id POS tercatat. CLV menunggu model churn.")
    return lines
