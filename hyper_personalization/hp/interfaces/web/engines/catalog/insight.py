from __future__ import annotations

from hp.interfaces.web.engines.catalog.builder import module

L = "insight"

MODULES = [
    module(
        "merch_insight", "MIN", "Merchandising Insight", L, 4, "planned",
        question="Perubahan perilaku pelanggan apa yang perlu diketahui Merchandising minggu ini?",
        summary="Laporan otomatis tentang pergeseran segmen, kategori yang tumbuh atau melemah, perpindahan merek, dan afinitas produk.",
        metric="Akurasi sinyal & adopsi oleh tim", channel="Laporan internal",
        inputs=["Agregat member x divisi x kuartal", "Segmen RFM", "Asosiasi produk"],
        outputs=["Insight mingguan untuk Merchandising", "Peringatan perubahan signifikan"],
        flow=[("Agregasi", "Perilaku per segmen dan kategori."), ("Deteksi", "Perubahan yang signifikan."), ("Narasi", "Insight yang dapat ditindaklanjuti.")],
        source=["Dokumen §2.10, §2.11 Merchandising", "Kesepakatan: laporan insight otomatis, Tahap 4"],
        deps=["segmentation", "affinity"],
    ),
    module(
        "store_ops", "STO", "Insight Toko untuk Store Ops", L, 4, "partial",
        question="Apa yang perlu disiapkan setiap toko agar keputusan mesin dapat dieksekusi tanpa kehabisan stok?",
        summary="Rencana stok per toko untuk SKU yang diuji, pola pelanggan per toko, dan peluang penawaran lokal.",
        metric="Stockout pada SKU yang diuji", channel="Laporan internal",
        inputs=["Penerima offer per toko", "Stok harian"],
        outputs=["Rencana stok per toko", "Pola pelanggan per toko"],
        flow=[("Proyeksi", "Penerima offer per toko."), ("Stok", "Kebutuhan tambahan per SKU."), ("Pola", "Perilaku pelanggan per toko.")],
        source=["Dokumen §2.11 Store Operations", "Kesepakatan: stockout dicegah sejak awal, bukan dicluster belakangan"],
        built=["Rencana stok per toko di paket tindakan promosi"],
        pending=["Pola pelanggan dan peluang lokal per toko"],
        deps=["promotion"],
    ),
    module(
        "demand", "PUR", "Sinyal Permintaan untuk Purchasing", L, 6, "partial",
        question="Sinyal permintaan agregat apa yang membantu Purchasing merencanakan pembelian?",
        summary="Agregat dari perilaku pelanggan dan rencana aksi mesin untuk forecasting. Forecast toko tidak disamakan dengan kebutuhan individu.",
        metric="Akurasi forecast vs metode saat ini", channel="Laporan internal",
        inputs=["Penjualan per SKU-toko-waktu", "Rencana aksi mesin"],
        outputs=["Sinyal permintaan per kategori dan toko"],
        flow=[("Agregasi", "SKU x toko x minggu."), ("Forecast", "Baseline musiman, lalu gradient boosting."), ("Uji", "Dibanding metode saat ini.")],
        built=[
               "Agregasi unit kategori x toko x minggu",
               "Tiga metode: minggu yang sama tahun lalu, rata-rata 4 minggu, regresi lag; dipilih otomatis lewat backtest WAPE 8 minggu",
               "Forecast 4 minggu untuk Purchasing (hp demand-forecast)"],
        pending=[
                 "Pembanding forecast yang dipakai Purchasing saat ini",
                 "Tingkat SKU dan efek promo/libur",
                 "Gradient boosting bila mengalahkan metode sederhana"],
        source=["Dokumen §2.11 Purchasing / Supply Chain, §5.4 time-series forecasting"],
        trigger="Tim Purchasing siap memakai sinyal dan memiliki pembanding forecast saat ini.",
        deps=["store_ops"],
    ),
    module(
        "economics", "EXE", "Customer Economics untuk Manajemen", L, 5, "partial",
        question="Berapa nilai tambah yang benar-benar dihasilkan personalisasi, dan di mana?",
        summary="KPI bisnis incremental lintas mesin: kontribusi tambahan, biaya diskon, retensi, dan nilai pelanggan.",
        metric="Incremental gross profit total", channel="Platform ini",
        inputs=["Hasil evaluasi setiap mesin", "Global holdout", "CLV"],
        outputs=["Ringkasan eksekutif per siklus", "Nilai tambah kumulatif vs holdout"],
        flow=[("Kumpulkan", "Hasil semua eksperimen."), ("Bandingkan", "Produksi vs global holdout."), ("Laporkan", "Nilai tambah bersih.")],
        source=["Dokumen §2.11 Executive Management, §9.2 business KPIs"],
        built=["Ringkasan keputusan per siklus untuk manajemen", "Platform Decision Intelligence ini",
               "Nilai kumulatif semua kebijakan promosi vs global holdout, termasuk yang sudah dihentikan, "
               "dengan batas bawah CI untuk business case",
               "Ekonomi pelanggan di ringkasan eksekutif: penjualan bersih, diskon tambahan, kontribusi bersih, "
               "retensi aktif 28 hari, kontribusi per Rp1 diskon, dan eksposur voucher maksimum"],
        pending=["Nilai kumulatif lintas mesin lain (RPL, WBK, CMP, dan seterusnya) saat mesin itu masuk produksi",
                 "Diskon dari voucher yang benar-benar ditukar (butuh promo_id POS)",
                 "CLV dalam ringkasan eksekutif (butuh model churn)"],
        deps=["holdout", "churn"],
    ),
]
