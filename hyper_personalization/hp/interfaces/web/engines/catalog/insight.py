from __future__ import annotations

from hp.interfaces.web.engines.catalog.builder import module

L = "insight"

MODULES = [
    module(
        "merch_insight", "MIN", "Merchandising Insight", L, 4, "partial",
        question="Perubahan perilaku pelanggan apa yang perlu diketahui Merchandising minggu ini?",
        summary="Laporan otomatis tentang pergeseran segmen, kategori yang tumbuh atau melemah, perpindahan merek, dan afinitas produk.",
        metric="Akurasi sinyal & adopsi oleh tim", channel="Laporan internal",
        inputs=["Agregat member x divisi x kuartal", "Segmen RFM", "Asosiasi produk"],
        outputs=["Insight mingguan untuk Merchandising", "Peringatan perubahan signifikan"],
        flow=[("Agregasi", "Perilaku per segmen dan kategori."), ("Deteksi", "Perubahan yang signifikan."), ("Narasi", "Insight yang dapat ditindaklanjuti.")],
        built=[
               "Perubahan mingguan penetrasi kategori dan belanja per pembeli, 4 vs 12 minggu dengan uji antar minggu (hp merch-insight)",
               "Rincian perubahan per divisi dan per segmen pelanggan untuk kategori yang berubah",
               "Pengiriman rutin setiap Senin lewat kanal alert (outbox, webhook, email) dari run harian"],
        source=["Dokumen §2.10, §2.11 Merchandising", "Kesepakatan: laporan insight otomatis, Tahap 4"],
        pending=[],
        blocked=[],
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
        built=[
               "Rencana stok per toko di paket tindakan promosi",
               "Pola pelanggan per toko: komposisi segmen dan kategori dengan penetrasi di bawah jaringan (hp store-insight)",
               "Peluang lokal digabung dengan ketersediaan: porsi SKU kosong di kategori peluang per toko",
               "Favorit member yang kosong per toko: porsi favorit kosong, member terdampak, dan belanja favorit "
               "terganggu per hari (store_ops__favorite_availability.csv)",
               "Toko dengan lebih dari 50% SKU tercatat kosong ditandai sebagai data stok tidak wajar"],
        source=["Dokumen §2.11 Store Operations", "Kesepakatan: stockout dicegah sejak awal, bukan dicluster belakangan"],
        pending=[],
        blocked=[],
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
               "Forecast 4 minggu untuk Purchasing (hp demand-forecast)",
               "Efek libur (Ramadan, menjelang Lebaran, minggu Lebaran, akhir tahun) dan forecast 50 SKU terlaris (purchasing__sku_demand_forecast.csv)",
               "Gradient boosting gabungan semua deret dibandingkan pada backtest yang sama; metode terbaik dipilih otomatis",
               "Permintaan tertahan karena stok kosong: SKU kosong di awal hari yang terjual dalam 28 hari terakhir, unit "
               "dan nilai per hari per toko x kategori (purchasing__lost_demand_stockout.csv)"],
        source=["Dokumen §2.11 Purchasing / Supply Chain, §5.4 time-series forecasting"],
        trigger="Tim Purchasing siap memakai sinyal dan memiliki pembanding forecast saat ini.",
        pending=[],
        blocked=[
                 "Pembanding forecast yang dipakai Purchasing saat ini"],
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
        built=["Ringkasan keputusan per siklus untuk manajemen", "Platform Pepito Member Hub ini",
               "Nilai kumulatif semua kebijakan promosi vs global holdout, termasuk yang sudah dihentikan, "
               "dengan batas bawah CI untuk business case",
               "Ekonomi pelanggan di ringkasan eksekutif: penjualan bersih, diskon tambahan, kontribusi bersih, "
               "retensi aktif 28 hari, kontribusi per Rp1 diskon, dan eksposur voucher maksimum",
               "Nilai kumulatif semua kebijakan produksi lintas mesin aksi vs global holdout, dengan rincian per mesin (hp executive)",
               "CLV 90 hari, nilai member yang menurun, dan CLV produksi vs holdout di ringkasan eksekutif",
               "Buku besar nilai per mesin dengan tingkat bukti terpisah: proyeksi eksperimen yang diteruskan, terukur "
               "di produksi vs global holdout, run-rate tahunan, dan tervalidasi Finance (config/finance_validation.json)",
               "Klaim total memakai global holdout gabungan tanpa hitung ganda; selisih jumlah per mesin dilaporkan "
               "sebagai tumpang tindih",
               "Net Value Created = run-rate dikurangi biaya program (governance ledger.program_cost_rp_per_year)"],
        pending=[],
        blocked=[
                 "promo_id POS untuk diskon yang benar-benar ditukar"],
        deps=["holdout", "churn"],
    ),
]
