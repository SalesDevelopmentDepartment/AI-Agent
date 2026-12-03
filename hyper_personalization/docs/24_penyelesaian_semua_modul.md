# Penyelesaian semua modul

Dokumen ini mencatat item pengembangan yang diselesaikan pada 2026-12-03 sehingga semua modul di katalog berstatus
"Sudah dibangun". Item yang menunggu pihak luar (data, integrasi, atau hasil eksperimen nyata) tetap tercatat di
bagian "Menunggu pihak luar" pada halaman modul, dan tidak menghalangi status tersebut.

## Model dan fondasi

| Modul | Yang ditambahkan | Perintah atau tempat |
|---|---|---|
| TIM | Survival Kaplan-Meier dibandingkan pada backtest yang sama | `hp backtest-timing` |
| CLV | BG/NBD + Gamma-Gamma dibandingkan pada backtest yang sama; model terbaik dipilih otomatis | `hp clv` |
| PRP | Kalibrasi Platt dengan Brier score; opsi governance `propensity_exclusion` (default mati) | `hp backtest-propensity` |
| AFF | SKU pelengkap per pasangan kategori pelengkap | `data_science__sku_complements.csv` |
| SBS | Preferensi merek yang sama (`same_brand_boost`) dengan pembanding di backtest | `hp backtest-substitute` |
| PUR | Efek libur, forecast 50 SKU terlaris, gradient boosting gabungan semua deret | `hp demand-forecast` |

## Petunjuk produk di payload

Lapisan `payload_hints` (governance `payload_hints`) menambah kolom pada payload sebelum TCH:

| Mesin | Kolom |
|---|---|
| CMP | `sku_hint`: SKU pelengkap yang paling sering muncul di keranjang berisi kategori jangkar |
| RPL, LOY | `routine_sku`, `routine_sku_in_stock`: SKU rutin member dan ketersediaannya di toko utama |
| DSC | `brand_hint`: merek yang sudah dibeli member dan tersedia di kategori baru, atau merek terpopuler |
| BND | `bundle_skus`, `bundle_price`, `bundle_regular_price`: pasangan SKU paket dan harganya |

## Pembelajaran kebijakan (UPL, NBA, BDT, OPT, CPL)

`hp learn-policy` membaca outcome semua eksperimen yang sudah selesai di semua mesin aksi
(`data_science__experiment_outcomes.csv` yang kini disimpan saat evaluasi), lalu menghasilkan:

- Tabel efek per segmen RFM × mesin (nilai bersih per member).
- Uplift per member (T-learner) dibanding tabel segmen dengan koefisien Qini pada data uji; yang menang dipakai.
- Bobot per segmen untuk NBA dan arbitrase lintas mesin, tetap dengan eksplorasi.
- Evaluasi off-policy (IPS) kebijakan baru dari propensitas yang tercatat per member.
- Bobot alokasi NBA dari Thompson sampling, dengan porsi minimum dan langkah perubahan dibatasi.
- Diskon per segmen dalam plafon anggaran (knapsack pilihan ganda, dibanding heuristik).

Hasil disimpan ke `outputs/policy/nba_policy.json`. Mesin baru memakainya bila governance `nba.mode` diubah ke
`value` (bobot per segmen) atau `adaptive` (bobot per segmen dan bobot Thompson). Default tetap `weighted`, sehingga
perilaku mesin tidak berubah sampai ada eksperimen nyata yang selesai.

## Ringkasan eksekutif dan kontak (EXE, CPL)

`hp executive` menulis `management__executive_summary.md`: nilai kumulatif semua kebijakan produksi lintas mesin
vs global holdout dengan rincian per mesin, CLV 90 hari dan nilai member yang menurun, dan opt-out menurut frekuensi
kontak. Opt-out per frekuensi adalah korelasi lintas member, bukan efek kausal.

## Eksperimen dan pengukuran

| Modul | Yang ditambahkan |
|---|---|
| BIA | Holdout Buy It Again (governance `bia_holdout_share`, default 10%); nilainya dilaporkan di laporan evaluasi |
| WBK | Lengan pesan tanpa voucher untuk 30% penerima (`arms` di config); dibandingkan dengan voucher dan kontrol |
| LOY | Tiga lengan: poin vs voucher diskon vs kontrol (`arms` di config) |
| TCH | Biaya dan batas push per periode (governance `timing_channel.channels`); biaya kanal di `finance__channel_cost.json` |

Lengan tambahan diacak di antara penerima. Estimasi utama tetap "program vs kontrol"; perbandingan antar lengan
ditampilkan terpisah di laporan evaluasi.

## Integrasi dan layanan

| Modul | Yang ditambahkan | Perintah |
|---|---|---|
| APP | Impor event voucher App ke `ml_stg.hp_offer_exposure`, idempoten per `event_key` | `hp import-app-events` |
| SRV | Antrean review untuk feedback penting (keamanan pangan, keselamatan, uang/poin, reputasi, berulang, ragu) | `hp classify-feedback` |
| AST | Pemeriksaan keterbumian setiap jawaban LLM; jawaban yang menyebut harga atau produk di luar fakta diganti templat | `hp assistant-eval` |
| SUP | Laporan kinerja per supplier | `hp supplier-report` |
| MIN | Rincian per divisi dan per segmen; dikirim setiap Senin lewat kanal alert dari run harian | `hp daily` |

## Simulasi

Dunia simulasi kini memodelkan respons per jenis program (parameter per skenario di `config/simulation.json`):
pengingat tanpa diskon (`reminder_log_odds`), poin (`points_perceived_value`, `points_cost_ratio`), bundle
(`bundle_attach`), dan jadwal kirim personal (`personal_timing_view_boost`). `hp sim-proof` menyertakan bagian CMP dan
DSC (atur dengan `--proof-program`), dan UI memberi halaman untuk CMP dan DSC (atur dengan `--program-page`).

## Dependensi

scipy dan scikit-learn ditambahkan. Setelah menarik perubahan, jalankan `uv sync`.
