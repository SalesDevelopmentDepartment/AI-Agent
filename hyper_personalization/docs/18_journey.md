# Shopping journey personal (JRN)

JRN menyusun urutan kategori di beranda App untuk setiap member. Event sesi App (lihat, cari, tambah ke keranjang)
belum tersedia, jadi versi ini memakai transaksi.

## Urutan kategori

Skor kategori per member = 70% porsi belanja terbaru (180 hari, bobot menurun dengan half-life 60 hari) + 30% skor
discovery (kemiripan kategori, sama dengan DSC). Lima kategori teratas ditulis ke
`app_team__home_ranking_RESTRICTED.csv` (`account_id`, `category`, `score`, `rank`).

```powershell
uv run hp journey --as-of 2026-12-03 --assume-app-consent
```

Shopping list memakai Buy It Again yang sudah ada.

## Backtest

Urutan dibuat dari data sebelum tanggal uji, lalu dibandingkan dengan kategori yang benar-benar dibeli 28 hari
sesudahnya (NDCG@5). Pembandingnya urutan populer yang sama untuk semua member.

```powershell
uv run hp backtest-journey --as-of 2026-12-03 --assume-app-consent
```

Hasil: `outputs/backtest/management__journey_backtest.md`. Uji A/B tampilan personal vs umum di App baru dapat
dijalankan setelah App mencatat event sesi.

## Konfigurasi

```json
"journey": {"k": 5, "half_life_days": 60, "lookback_days": 180, "discovery_weight": 0.3}
```
