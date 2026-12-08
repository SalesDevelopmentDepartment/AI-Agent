from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.customer import affinity, clustering, clv, propensity, timing_backtest
from hp.domain.customer.features import account_features
from hp.domain.customer.segmentation import rfm_segments
from hp.domain.insight import merch_store
from hp.domain.offer import hints
from hp.domain.planning.rules import top_categories


def _pct(v) -> str:
    return "-" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.1%}"


def run_affinity(lines: pd.DataFrame, as_of, n_categories: int = 30) -> tuple[dict, dict]:
    cats = top_categories(lines, as_of, n_categories)
    rel = affinity.category_relations(lines, as_of, categories=cats)
    files = {"data_science__category_relations.csv": rel,
             "app_team__member_affinity_RESTRICTED.csv": affinity.member_affinity(lines, as_of)}
    comp = rel[rel["relation"] == affinity.COMPLEMENT].head(10)
    sku = [hints.complement_skus(lines, as_of, r.category_a, r.category_b).assign(anchor=r.category_a,
                                                                                   complement=r.category_b)
           for r in comp.itertuples()]
    sku = pd.concat(sku, ignore_index=True) if sku else pd.DataFrame(columns=["anchor", "complement", "sku"])
    files["data_science__sku_complements.csv"] = sku
    counts = rel["relation"].value_counts().to_dict()
    md = ["# Afinitas dan asosiasi kategori (AFF)", "",
          f"Dari {len(rel):,} pasangan kategori: {counts.get(affinity.COMPLEMENT, 0)} pelengkap (sering dalam satu "
          f"keranjang), {counts.get(affinity.SUBSTITUTE, 0)} substitusi (dibeli member yang sama tetapi jarang "
          "bersamaan).", "", "| Kategori A | Kategori B | Hubungan | Lift keranjang | Lift member |", "|---|---|---|---|---|"]
    for r in rel[rel["relation"] != affinity.NEUTRAL].head(15).itertuples():
        md.append(f"| {r.category_a} | {r.category_b} | {r.relation} | {r.basket_lift:.2f} | {r.member_lift:.2f} |")
    md += ["", f"SKU pelengkap untuk {comp.shape[0]} pasangan pelengkap teratas ada di `data_science__sku_complements.csv` "
           "(SKU kategori pelengkap yang paling sering muncul di keranjang berisi kategori jangkar). CMP memakai daftar "
           "yang sama sebagai `sku_hint` di payload."]
    return files, {"report": "\n".join(md) + "\n", "relations": counts}


def run_timing(lines: pd.DataFrame, as_of, n_categories: int = 8) -> dict:
    res = timing_backtest.run(lines, as_of, top_categories(lines, as_of, n_categories))
    if not res.get("available"):
        return {**res, "report": "# Backtest waktu pembelian (TIM)\n\nData belum cukup.\n"}
    m = res["mae_days"]
    label = {"shrunk": "Interval dengan shrinkage (dipakai mesin)", "raw": "Median mentah member",
             "population": "Median populasi", "survival": "Survival Kaplan-Meier (median sisa waktu)"}
    md = ["# Backtest waktu pembelian (TIM)", "",
          f"Prediksi tanggal beli berikutnya dibuat per {res['as_of']} untuk {res['members']:,} member-kategori, lalu "
          f"dibandingkan dengan pembelian nyata {res['horizon_days']} hari berikutnya.", "",
          "| Metode | Rata-rata selisih (hari) |", "|---|---|"]
    md += [f"| {label[k]} | {v:.1f} |" for k, v in sorted(m.items(), key=lambda x: x[1])]
    md += ["", f"Metode terbaik: **{label[res['best']]}**."
           + ("" if res["best"] == "shrunk" else " Mesin sebaiknya beralih ke metode ini untuk skor jatuh tempo.")]
    return {**res, "report": "\n".join(md) + "\n"}


def run_clv(lines: pd.DataFrame, as_of) -> tuple[dict, dict]:
    change = clv.frequency_change(lines, as_of)
    value = clv.value_forecast(lines, as_of)
    bt = clv.backtest(lines, as_of)
    md = ["# Risiko tidak aktif dan nilai pelanggan (CLV)", "",
          f"{int(change['declining'].sum()):,} dari {len(change):,} member rutin menunjukkan penurunan frekuensi yang "
          "signifikan (uji Poisson, 90 hari terakhir dibanding 275 hari sebelumnya)."]
    if bt.get("available"):
        label = {"model": "model frekuensi sederhana", "bgnbd": "BG/NBD + Gamma-Gamma"}
        md += ["", f"Backtest nilai 90 hari dari {bt['as_of']} (WAPE, makin kecil makin baik):", "",
               "| Model | WAPE |", "|---|---|",
               f"| Model frekuensi sederhana | {bt['wape_model']:.1%} |", f"| BG/NBD + Gamma-Gamma | {bt['wape_bgnbd']:.1%} |",
               f"| Pembanding naif (90 hari terakhir terulang) | {bt['wape_naive']:.1%} |", "",
               f"Yang dipakai: **{label[bt['best']]}**. 20% member dengan nilai prediksi tertinggi menyumbang "
               f"{bt['top20_share_actual']:.0%} kontribusi nyata."]
    files = {"data_science__frequency_change_RESTRICTED.csv": change,
             "data_science__value_forecast_RESTRICTED.csv": value}
    return files, {"backtest": bt, "declining": int(change["declining"].sum()), "report": "\n".join(md) + "\n"}


def run_propensity(lines: pd.DataFrame, as_of, n_categories: int = 5) -> dict:
    rows = [propensity.backtest(lines, as_of, c) for c in top_categories(lines, as_of, n_categories)]
    ok = [r for r in rows if r.get("available")]
    wins = [r for r in ok if r["auc_model"] > r["auc_baseline"] + 0.01]
    md = ["# Purchase propensity (PRP)", "",
          "Regresi logistik peluang beli kategori dalam 28 hari, dilatih 56 hari lalu dan diuji 28 hari lalu, dibanding "
          "skor yang dipakai mesin sekarang (afinitas × bobot keterlambatan).", "",
          "Peluang dikalibrasi (Platt) pada 30% data latih terakhir; Brier score yang lebih kecil berarti peluang lebih jujur.", "",
          "| Kategori | Member uji | Laju beli | AUC model | AUC skor mesin | Brier mentah | Brier kalibrasi |",
          "|---|---|---|---|---|---|---|"]
    md += [f"| {r['category']} | {r['members']:,} | {_pct(r['base_rate'])} | {r['auc_model']:.3f} | {r['auc_baseline']:.3f} "
           f"| {r['brier_raw']:.4f} | {r['brier_calibrated']:.4f} |" for r in ok]
    md += ["", f"Model lebih tepat memprediksi siapa yang akan membeli di {len(wins)} dari {len(ok)} kategori.", "",
           "Catatan penting: peluang beli yang tinggi tidak sama dengan efek voucher yang tinggi. Targeting mesin sengaja "
           "tidak memilih member yang hampir pasti membeli, karena voucher untuk mereka hanya menjadi subsidi. Karena itu "
           "PRP tidak menggantikan skor targeting. PRP layak dipakai sebagai pembatas (misalnya mengecualikan member "
           "dengan peluang beli sangat tinggi), dan manfaatnya harus dibuktikan lewat eksperimen. Opsi itu tersedia di "
           "governance `propensity_exclusion` (default mati): member dengan peluang terkalibrasi di atas ambang dikeluarkan "
           "dari kelayakan promosi dengan alasan `near_certain_buyer`."]
    return {"categories": rows, "wins": len(wins), "tested": len(ok), "report": "\n".join(md) + "\n"}


def run_segments(lines: pd.DataFrame, as_of, k: int = 6) -> tuple[dict, dict]:
    res = clustering.compare(lines, as_of, k)
    assign = res.pop("assignments")
    md = ["# Segmentasi pelanggan (SEG)", "",
          f"K-Means {k} kelompok dibanding segmen RFM untuk {res['members']:,} member aktif.", "",
          "| Ukuran | K-Means | RFM |", "|---|---|---|",
          f"| Stabilitas: member di segmen yang sama setelah 28 hari | {res['stability_kmeans']:.0%} | {res['stability_rfm']:.0%} |",
          f"| Keterpisahan: porsi variasi yang dijelaskan segmen | {res['separation_kmeans']:.0%} | {res['separation_rfm']:.0%} |",
          "", "| Kelompok | Hari sejak kunjungan | Kunjungan 12 bulan | Belanja 12 bulan | Member |", "|---|---|---|---|---|"]
    md += [f"| {p['cluster']} | {p['recency_days']:,.0f} | {p['trips_365']:,.0f} | {p['sales_365']:,.0f} | {p['members']:,} |"
           for p in res["profiles"]]
    files = {"data_science__kmeans_segments_RESTRICTED.csv": assign.rename("cluster").reset_index()}
    return files, {**res, "report": "\n".join(md) + "\n"}


def run_merch(lines: pd.DataFrame, as_of, products: pd.DataFrame | None = None) -> tuple[dict, dict]:
    ch = merch_store.category_changes(lines, as_of)
    alerts = ch[ch["alert"]] if len(ch) else ch
    div = merch_store.division_changes(lines, products, as_of)
    seg = rfm_segments(account_features(lines, pd.Timestamp(as_of)))
    by_seg = merch_store.segment_breakdown(lines, as_of, alerts["category"].head(5).tolist() if len(alerts) else [],
                                           seg.set_index(seg["account_id"].astype(str))["segment"].astype(str))
    md = ["# Insight mingguan untuk Merchandising (MIN)", "",
          "Rata-rata mingguan penetrasi kategori (porsi member aktif minggu itu yang membeli) dan belanja per pembeli, "
          f"4 minggu penuh terakhir dibanding 12 minggu sebelumnya. {len(alerts)} kategori berubah signifikan "
          "(|z| minimal 3 antar minggu).", "",
          "| Kategori | Penetrasi kini | Sebelumnya | Perubahan | Belanja per pembeli kini | Sebelumnya |", "|---|---|---|---|---|---|"]
    md += [f"| {r.category} | {r.penetration_recent:.1%} | {r.penetration_base:.1%} | {r.penetration_change:+.1%} | "
           f"{r.spend_per_buyer_recent:,.0f} | {r.spend_per_buyer_base:,.0f} |" for r in alerts.head(15).itertuples()]
    if len(div):
        md += ["", "## Per divisi", "", "| Divisi | Penetrasi kini | Sebelumnya | Perubahan | z |", "|---|---|---|---|---|"]
        md += [f"| {r.division} | {r.penetration_recent:.1%} | {r.penetration_base:.1%} | {r.penetration_change:+.1%} | "
               f"{r.z:+.1f} |" for r in div.head(15).itertuples()]
    if len(by_seg):
        md += ["", "## Kategori yang berubah, per segmen pelanggan", "",
               "| Kategori | Segmen | Penetrasi kini | Sebelumnya | Perubahan |", "|---|---|---|---|---|"]
        md += [f"| {r.category} | {r.segment} | {r.penetration_recent:.1%} | {r.penetration_base:.1%} | "
               f"{r.penetration_change:+.1%} |" for r in by_seg.sort_values(["category", "segment"]).itertuples()]
    files = {"merchandising__category_changes.csv": ch, "merchandising__division_changes.csv": div,
             "merchandising__segment_changes.csv": by_seg}
    top = [f"{r.category} {r.penetration_change:+.1%}" for r in alerts.head(5).itertuples()]
    return files, {"alerts": int(len(alerts)), "top": top, "report": "\n".join(md) + "\n"}


def _rp(v: float) -> str:
    return f"Rp{v:,.0f}".replace(",", ".")


def _out(r, stock: bool) -> str:
    if not stock:
        return ""
    return f" {r.out_share:.0%} |" if r.out_share == r.out_share else " — |"


def run_store(lines: pd.DataFrame, accounts: pd.DataFrame, as_of, ds: dict | None = None) -> tuple[dict, dict]:
    opp, mix = merch_store.store_patterns(lines, accounts, as_of)
    so = (ds or {}).get("stockout")
    if so is not None and (ds or {}).get("store_sku") is not None:
        cat = lines.dropna(subset=["sku", "category"]).drop_duplicates("sku")
        cat = cat.set_index(cat["sku"].astype(str))["category"]
        opp = opp.merge(merch_store.category_out_share(ds["store_sku"], so, cat), on=["store_id", "category"], how="left")
    stock = "out_share" in opp
    md = ["# Pola pelanggan per toko (STO)", "",
          f"{mix.shape[0]} toko dengan minimal 50 member aktif. Peluang lokal = kategori yang penetrasinya di toko jauh di "
          "bawah rata-rata jaringan.", "",
          "| Toko | Kategori | Penetrasi toko | Jaringan | Indeks |" + (" SKU kosong |" if stock else ""),
          "|---|---|---|---|---|" + ("---|" if stock else "")]
    md += [f"| {r.store_id} | {r.category} | {r.store_penetration:.1%} | {r.chain_penetration:.1%} | {r.index:.2f} |"
           + _out(r, stock) for r in opp.head(20).itertuples()]
    files = {"store_ops__local_opportunities.csv": opp, "store_ops__segment_mix.csv": mix}
    meta = {"stores": int(mix.shape[0])}
    if so is not None:
        av = merch_store.store_availability(lines, accounts, so, as_of)
        files["store_ops__favorite_availability.csv"] = av
        day = (ds or {}).get("stock_date")
        when = f" (stok awal {pd.Timestamp(day).date()})" if day is not None else ""
        md += ["", f"## Favorit member yang kosong per toko{when}", "",
               "| Toko | Member | Favorit kosong | Member terdampak | Belanja favorit terganggu per hari |",
               "|---|---|---|---|---|"]
        md += [f"| {r.store_id} | {int(r.members):,} | {r.share_out:.1%} | {int(r.members_hit):,} | "
               f"{_rp(r.value_out_per_day_rp)} |".replace(",", ".") for r in av.head(15).itertuples()]
        odd = merch_store.odd_store_shares(ds["store_sku"], so)
        if len(odd):
            md += ["", "Toko dengan lebih dari 50% SKU tercatat kosong (kemungkinan toko tidak aktif atau data stok tidak "
                   "wajar; dikecualikan dari AVR): " + ", ".join(f"{k} ({v:.0%})" for k, v in odd.items()) + "."]
            meta["odd_stores"] = sorted(odd.index)
        meta["favorite_share_out"] = float(av["pairs_out"].sum() / av["favorite_pairs"].sum()) if len(av) else 0.0
    return files, {**meta, "report": "\n".join(md) + "\n"}
