# 5. Insight Fungsi Bisnis

> Dokumen ini dihasilkan dari katalog modul (`hp/interfaces/web/engines/catalog/`) dan `config/team.json`. Jangan diubah langsung: ubah katalog, lalu jalankan `uv run hp docs`.

Keluaran agregat untuk tim yang tidak berhadapan langsung dengan pelanggan.

Rujukan dokumen strategi: Dokumen §2.10–2.11. Jumlah modul: 4.

[Kembali ke ringkasan program](README.md)

### MIN · Merchandising Insight

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/min-merch-insight` |
| Ukuran keberhasilan | Akurasi sinyal & adopsi oleh tim |
| Kanal atau pemakai | Laporan internal |
| Bergantung pada | SEG Segmentasi Pelanggan, AFF Afinitas & Asosiasi Produk |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Perubahan perilaku pelanggan apa yang perlu diketahui Merchandising minggu ini?

Laporan otomatis tentang pergeseran segmen, kategori yang tumbuh atau melemah, perpindahan merek, dan afinitas produk.

**Alur kerja**

1. **Agregasi**: Perilaku per segmen dan kategori.
2. **Deteksi**: Perubahan yang signifikan.
3. **Narasi**: Insight yang dapat ditindaklanjuti.

**Data yang dibutuhkan**

- Agregat member x divisi x kuartal
- Segmen RFM
- Asosiasi produk

**Keluaran**

- Insight mingguan untuk Merchandising
- Peringatan perubahan signifikan

**Sudah dibangun**

- Perubahan mingguan penetrasi kategori dan belanja per pembeli, 4 vs 12 minggu dengan uji antar minggu (hp merch-insight)
- Rincian perubahan per divisi dan per segmen pelanggan untuk kategori yang berubah
- Pengiriman rutin setiap Senin lewat kanal alert (outbox, webhook, email) dari run harian

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Dokumen §2.10, §2.11 Merchandising
- Kesepakatan: laporan insight otomatis, Tahap 4

### STO · Insight Toko untuk Store Ops

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/sto-store-ops` |
| Ukuran keberhasilan | Stockout pada SKU yang diuji |
| Kanal atau pemakai | Laporan internal |
| Bergantung pada | PRM Personalized Promotion |
| Dipakai oleh | PUR Sinyal Permintaan untuk Purchasing |

**Pertanyaan bisnis:** Apa yang perlu disiapkan setiap toko agar keputusan mesin dapat dieksekusi tanpa kehabisan stok?

Rencana stok per toko untuk SKU yang diuji, pola pelanggan per toko, dan peluang penawaran lokal.

**Alur kerja**

1. **Proyeksi**: Penerima offer per toko.
2. **Stok**: Kebutuhan tambahan per SKU.
3. **Pola**: Perilaku pelanggan per toko.

**Data yang dibutuhkan**

- Penerima offer per toko
- Stok harian

**Keluaran**

- Rencana stok per toko
- Pola pelanggan per toko

**Sudah dibangun**

- Rencana stok per toko di paket tindakan promosi
- Pola pelanggan per toko: komposisi segmen dan kategori dengan penetrasi di bawah jaringan (hp store-insight)
- Peluang lokal digabung dengan ketersediaan: porsi SKU kosong di kategori peluang per toko
- Favorit member yang kosong per toko: porsi favorit kosong, member terdampak, dan belanja favorit terganggu per hari (store_ops__favorite_availability.csv)
- Toko dengan lebih dari 50% SKU tercatat kosong ditandai sebagai data stok tidak wajar

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Dokumen §2.11 Store Operations
- Kesepakatan: stockout dicegah sejak awal, bukan dicluster belakangan

### PUR · Sinyal Permintaan untuk Purchasing

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/pur-demand` |
| Ukuran keberhasilan | Akurasi forecast vs metode saat ini |
| Kanal atau pemakai | Laporan internal |
| Bergantung pada | STO Insight Toko untuk Store Ops |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Sinyal permintaan agregat apa yang membantu Purchasing merencanakan pembelian?

Agregat dari perilaku pelanggan dan rencana aksi mesin untuk forecasting. Forecast toko tidak disamakan dengan kebutuhan individu.

**Alur kerja**

1. **Agregasi**: SKU x toko x minggu.
2. **Forecast**: Baseline musiman, lalu gradient boosting.
3. **Uji**: Dibanding metode saat ini.

**Data yang dibutuhkan**

- Penjualan per SKU-toko-waktu
- Rencana aksi mesin

**Keluaran**

- Sinyal permintaan per kategori dan toko

**Sudah dibangun**

- Agregasi unit kategori x toko x minggu
- Tiga metode: minggu yang sama tahun lalu, rata-rata 4 minggu, regresi lag; dipilih otomatis lewat backtest WAPE 8 minggu
- Forecast 4 minggu untuk Purchasing (hp demand-forecast)
- Efek libur (Ramadan, menjelang Lebaran, minggu Lebaran, akhir tahun) dan forecast 50 SKU terlaris (purchasing__sku_demand_forecast.csv)
- Gradient boosting gabungan semua deret dibandingkan pada backtest yang sama; metode terbaik dipilih otomatis
- Permintaan tertahan karena stok kosong: SKU kosong di awal hari yang terjual dalam 28 hari terakhir, unit dan nilai per hari per toko x kategori (purchasing__lost_demand_stockout.csv)

**Menunggu pihak luar**

- Pembanding forecast yang dipakai Purchasing saat ini

**Pemicu untuk mulai:** Tim Purchasing siap memakai sinyal dan memiliki pembanding forecast saat ini.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §2.11 Purchasing / Supply Chain, §5.4 time-series forecasting

### EXE · Customer Economics untuk Manajemen

| | |
|---|---|
| Tahap | 5 · Next Best Action |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/exe-economics` |
| Ukuran keberhasilan | Incremental gross profit total |
| Kanal atau pemakai | Platform ini |
| Bergantung pada | HLD Global Holdout, CLV Risiko Tidak Aktif & CLV |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Berapa nilai tambah yang benar-benar dihasilkan personalisasi, dan di mana?

KPI bisnis incremental lintas mesin: kontribusi tambahan, biaya diskon, retensi, dan nilai pelanggan.

**Alur kerja**

1. **Kumpulkan**: Hasil semua eksperimen.
2. **Bandingkan**: Produksi vs global holdout.
3. **Laporkan**: Nilai tambah bersih.

**Data yang dibutuhkan**

- Hasil evaluasi setiap mesin
- Global holdout
- CLV

**Keluaran**

- Ringkasan eksekutif per siklus
- Nilai tambah kumulatif vs holdout

**Sudah dibangun**

- Ringkasan keputusan per siklus untuk manajemen
- Platform Pepito Member Hub ini
- Nilai kumulatif semua kebijakan promosi vs global holdout, termasuk yang sudah dihentikan, dengan batas bawah CI untuk business case
- Ekonomi pelanggan di ringkasan eksekutif: penjualan bersih, diskon tambahan, kontribusi bersih, retensi aktif 28 hari, kontribusi per Rp1 diskon, dan eksposur voucher maksimum
- Nilai kumulatif semua kebijakan produksi lintas mesin aksi vs global holdout, dengan rincian per mesin (hp executive)
- CLV 90 hari, nilai member yang menurun, dan CLV produksi vs holdout di ringkasan eksekutif
- Buku besar nilai per mesin dengan tingkat bukti terpisah: proyeksi eksperimen yang diteruskan, terukur di produksi vs global holdout, run-rate tahunan, dan tervalidasi Finance (config/finance_validation.json)
- Klaim total memakai global holdout gabungan tanpa hitung ganda; selisih jumlah per mesin dilaporkan sebagai tumpang tindih
- Net Value Created = run-rate dikurangi biaya program (governance ledger.program_cost_rp_per_year)

**Menunggu pihak luar**

- promo_id POS untuk diskon yang benar-benar ditukar

**Kriteria selesai Tahap 5:** Dalam eksperimen, kebijakan NBA mengalahkan kebijakan satu-aksi terbaik dari Tahap 4.

**Dasar kesepakatan**

- Dokumen §2.11 Executive Management, §9.2 business KPIs
