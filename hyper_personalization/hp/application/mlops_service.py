from __future__ import annotations

import hashlib
import json

import pandas as pd

from hp.domain.mlops.drift import level, profile, psi

FEATURES = {"score": "Skor targeting", "affinity": "Afinitas kategori", "overdue_ratio": "Rasio jatuh tempo beli",
            "trips_365": "Trip 12 bulan", "sales_365": "Belanja 12 bulan", "recency_days": "Hari sejak transaksi",
            "avg_basket_365": "Rata-rata basket"}
STOP_REASON = {"guardrail": "guardrail produksi dilanggar", "holdout_negative": "dampak kumulatif negatif terhadap global holdout"}
LIMITATIONS = [
    "Skor adalah aturan afinitas × jatuh tempo beli, bukan model yang dilatih; tidak ada estimasi efek per pelanggan.",
    "Exposure dan redeem belum dibaca mesin, sehingga efek dihitung secara ITT terhadap seluruh account yang diacak.",
    "Hanya member app dengan transaksi teridentifikasi yang dapat dijangkau; transaksi anonim tidak terlihat.",
    "Global holdout dikeluarkan dari eksperimen dan produksi; populasi uji sekitar 10% lebih kecil.",
]


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:12]


def feature_frame(scored: pd.DataFrame, account_profile: pd.DataFrame) -> pd.DataFrame:
    e = scored[scored["eligible"]].copy()
    e["account_id"] = e["account_id"].astype(str)
    p = account_profile.copy()
    p["account_id"] = p["account_id"].astype(str)
    cols = [c for c in FEATURES if c in p.columns and c not in e.columns]
    return e.merge(p[["account_id"] + cols], on="account_id", how="left")


def feature_profiles(frame: pd.DataFrame) -> dict:
    return {f: profile(frame[f]) for f in FEATURES if f in frame.columns}


def drift_report(reference: dict, frame: pd.DataFrame, thresholds: dict) -> dict:
    warn, alert = float(thresholds.get("psi_warning", 0.1)), float(thresholds.get("psi_alert", 0.25))
    feats = {}
    for f, ref in reference.items():
        if f not in frame.columns:
            continue
        v = psi(ref, frame[f])
        feats[f] = {"label": FEATURES.get(f, f), "psi": v, "level": level(v, warn, alert)}
    order = ["stabil", "tidak terukur", "waspada", "alert"]
    worst = max((x["level"] for x in feats.values()), key=order.index, default="tidak terukur")
    return {"features": feats, "level": worst, "psi_warning": warn, "psi_alert": alert,
            "alerts": [f"{x['label']}: PSI {x['psi']:.3f}" for x in feats.values() if x["level"] == "alert"]}


def drift_lines(r: dict) -> list[str]:
    lines = [f"- Status drift: **{r['level']}** (waspada PSI >= {r['psi_warning']}, alert PSI >= {r['psi_alert']})."]
    for x in r["features"].values():
        lines.append(f"- {x['label']}: PSI {x['psi']:.3f} ({x['level']})" if x["psi"] is not None
                     else f"- {x['label']}: tidak terukur")
    if r["level"] == "alert":
        lines.append("- Populasi saat ini berbeda nyata dari saat kebijakan diuji. Bukti eksperimen mungkin tidak lagi "
                     "berlaku penuh; evaluasi global holdout menjadi acuan dampak sebenarnya.")
    return lines


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:.4g}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def _pct(v) -> str:
    return f"{v:.1%}" if isinstance(v, (int, float)) else "tidak diketahui"


def model_card(entry: dict) -> str:
    d, t = entry["data"], entry["targeting"]
    md = [f"# Model card: {entry['policy_version']}", "",
          f"- Eksperimen: {entry['experiment_id']} · kategori {entry['category']}",
          f"- Status: **{entry['status']}** · terdaftar {entry['registered_at']}", "",
          "## Tujuan dan keputusan", "",
          "Memilih member yang menerima voucher kategori dan membuktikan lewat eksperimen acak apakah offer itu "
          "menambah kontribusi bersih. Harga dasar tidak dipersonalisasi.", "",
          "## Data", "",
          f"- Tanggal keputusan: {d['as_of']} · periode transaksi {d['lines_from']} s.d. {d['lines_to']}",
          f"- Member app: {d['n_accounts']:,} · eligible: {d['n_eligible']:,} · line transaksi: {d['n_lines']:,}",
          f"- Porsi sales teridentifikasi: {_pct(d.get('identity_share_sales'))} · "
          f"porsi COGS diimputasi: {_pct(d.get('share_sales_cogs_imputed'))}", "",
          "## Skor targeting", "",
          f"- Skor = afinitas kategori × gain jatuh tempo beli; afinitas minimum {t.get('min_affinity')}, "
          f"porsi teratas {t.get('top_share')}.",
          f"- Gain jatuh tempo: {json.dumps(t.get('overdue_gain'), sort_keys=True)}", "",
          "## Desain uji", ""]
    md += [f"- {k}: {_fmt(v)}" for k, v in entry["design"].items()]
    md += ["", "## Hasil", ""]
    r = entry.get("result")
    md += ([f"- Keputusan: **{r['decision']}** pada {r['date']}"]
           + ([f"- Efek kontribusi bersih per account: {_fmt(r['est'])} (CI {_fmt(r['ci'][0])} s.d. {_fmt(r['ci'][1])})"]
              if r.get("est") is not None else []) if r else ["- Belum ada keputusan."])
    s = entry.get("stopped")
    md += [f"- Dihentikan dari produksi pada {s['date']} karena {STOP_REASON.get(s['reason'], s['reason'])}"] if s else []
    md += ["", "## Versi dan persetujuan", "",
           f"- Versi kode: {entry['code_version']}",
           f"- Hash konfigurasi: {entry['config_hash']} · hash governance: {entry['governance_hash']}",
           f"- Persetujuan: {entry['approval']}", "",
           "## Distribusi fitur saat diuji", "", "| Fitur | n | Rata-rata | Median |", "|---|---|---|---|"]
    md += [f"| {FEATURES.get(f, f)} | {p['n']:,} | {_fmt(p['mean'])} | {_fmt(p['median'])} |"
           for f, p in entry["feature_profile"].items() if p["n"]]
    md += ["", "## Batasan", ""] + [f"- {x}" for x in LIMITATIONS + entry.get("extra_limitations", [])]
    md += ["", "## Rencana rollback", "", f"- {entry['rollback']}"]
    return "\n".join(md) + "\n"
