# Modul fondasi dan insight

Tujuh modul yang dipindahkan dari Adi ke Tristan pada 2026-12-03. Semuanya dijalankan dari CLI, menulis file ke
`outputs/insight` (bisa diganti dengan `--out`), dan menyertakan laporan management serta backtest bila relevan.

| Modul | Perintah | Isi | Pembanding |
|---|---|---|---|
| AFF | `hp affinity` | Afinitas kategori per member; pasangan kategori pelengkap vs substitusi | Lift keranjang vs lift member |
| TIM | `hp backtest-timing` | Prediksi tanggal beli berikutnya per member-kategori | Shrinkage vs median mentah member vs median populasi |
| CLV | `hp clv` | Penurunan frekuensi (uji Poisson), nilai 90 hari, peluang masih aktif | Backtest WAPE vs 90 hari terakhir terulang |
| PRP | `hp backtest-propensity` | Regresi logistik peluang beli kategori 28 hari | AUC vs skor targeting mesin |
| SEG | `hp segments` | K-Means 6 kelompok | Stabilitas 28 hari dan keterpisahan vs RFM |
| MIN | `hp merch-insight` | Perubahan mingguan penetrasi kategori dan belanja per pembeli | Uji antar minggu, 4 vs 12 minggu |
| STO | `hp store-insight` | Komposisi segmen per toko dan peluang kategori lokal | Indeks penetrasi toko vs jaringan |

## Catatan penting

- **PRP bukan pengganti targeting.** Peluang beli yang tinggi tidak sama dengan efek voucher yang tinggi. Targeting
  mesin sengaja tidak memilih member yang hampir pasti membeli, karena voucher untuk mereka menjadi subsidi. PRP layak
  diuji sebagai pembatas, dan manfaatnya harus dibuktikan lewat eksperimen.
- **Model yang lebih rumit hanya dipakai bila menang di backtest yang sama.** CLV membandingkan BG/NBD + Gamma-Gamma
  dengan model sederhana dan memilih yang WAPE-nya lebih kecil; TIM membandingkan survival Kaplan-Meier dengan
  interval shrinkage yang dipakai mesin. Detail lanjutan ada di docs/24.
- **MIN membandingkan rata-rata mingguan**, bukan total periode, supaya jendela yang lebih panjang tidak tampak
  "lebih tinggi" dengan sendirinya.
- File berakhiran `_RESTRICTED` berisi ID member dan tidak boleh dibagikan di luar sistem eksekusi.
