# Substitusi (SBS), in-store (STR), layanan (SRV), dan permintaan (PUR)

Empat modul ini bukan mesin voucher. Mereka menghasilkan rekomendasi, file untuk tim lain, atau sinyal agregat.

## SBS: alternatif SKU

- Pasangan pengganti dihitung per kategori: dua SKU yang sering dibeli oleh member yang sama secara bergantian, tetapi
  jarang dalam keranjang yang sama.
- `uv run hp substitutes --as-of <tanggal>` menulis `app_team__substitutes_RESTRICTED.csv`: tiga alternatif untuk
  hingga tiga SKU favorit setiap member. Bila sumber stok tersedia (`--source pg`), SKU yang stoknya habis dibuang.
- `uv run hp backtest-substitute --as-of <tanggal>` mengukur seberapa sering alternatif kita memuat SKU baru yang
  benar-benar dibeli member saat ia pindah dari SKU biasanya, dibanding SKU terpopuler di kategori.

## STR: voucher aktif untuk POS dan struk digital

`uv run hp pos-offers --as-of <tanggal> [--simulate]` menggabungkan semua voucher yang berlaku hari itu dari semua
mesin ke `pos__active_offers_RESTRICTED.csv`, lengkap dengan pesan struk sesuai jenis penawaran. Integrasi POS untuk
menampilkan dan mencatatnya di kasir belum ada.

## SRV: konteks staf dan feedback

- `uv run hp staff-card --account <id> --as-of <tanggal>` menampilkan kartu data minimum: frekuensi, hari sejak
  kunjungan terakhir, tiga kategori favorit, dan voucher aktif. Tanpa nama, nomor HP, atau data pribadi lain.
- `uv run hp classify-feedback --input feedback.csv --text-col text` mengklasifikasikan tema (harga, stok, pelayanan,
  kebersihan, promo, aplikasi, kualitas produk) dan sentimen. Klasifikasi memakai LLM lokal di server Ollama
  (`config/llm.json`, bisa diganti dengan env var `HP_OLLAMA_URL`); bila server tidak terjangkau atau jawabannya tidak
  valid, dipakai aturan kata kunci. Tambahkan `--no-llm` untuk aturan saja.

## PUR: sinyal permintaan untuk Purchasing

`uv run hp demand-forecast --as-of <tanggal>` membuat forecast unit kategori × toko × minggu. Tiga metode dibacktest
pada 8 minggu terakhir (WAPE): minggu yang sama tahun lalu, rata-rata 4 minggu, dan regresi lag 1, 2, 4, 52 minggu.
Metode terbaik dipakai untuk forecast 4 minggu ke depan (`purchasing__demand_forecast.csv`). Forecast ini sinyal
agregat, bukan kebutuhan per pelanggan; perbandingan dengan forecast Purchasing saat ini menunggu data pembanding.
