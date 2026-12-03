# Mesin bundle (BND)

BND memberi diskon kategori kedua bila dibeli bersama kategori jangkar dalam satu transaksi. Sasarannya member yang
sudah membeli kedua kategori tetapi jarang dalam keranjang yang sama. Seperti mesin lain, BND berjalan sebagai
eksperimen terkontrol.

## Cara memilih

| Tahap | Aturan | Konfigurasi |
|---|---|---|
| Kandidat | Pasangan kategori dari asosiasi keranjang yang sama dengan CMP | governance `bundle` |
| Jangkar | Membeli kategori jangkar dalam 90 hari terakhir | `eligibility.anchor_days` |
| Kategori kedua | Pernah membeli kategori kedua dalam 12 bulan | - |
| Jarang bersamaan | Porsi kunjungan jangkar yang juga memuat kategori kedua paling banyak 20% | `eligibility.max_together_rate` |
| Target (S=1) | 30% skor tertinggi: rata-rata geometris porsi belanja kedua kategori × ruang untuk beli bersama | `targeting.top_share` |

## Penawaran

Diskon kategori kedua, dengan tingkat diskon terkecil yang menjaga margin. Payload membawa kolom `bundle_with` berisi
kategori jangkar, dan paket tindakan meminta tim POS membuat aturan diskon yang hanya berlaku bila kedua kategori ada
dalam satu transaksi.

## Gate detektabilitas

Bundle tidak menambah kunjungan, hanya isi keranjang. Batas atasnya karena itu tidak memasukkan kontribusi satu
kunjungan penuh: (1 − peluang member membeli kategori kedua dalam masa voucher) × (kontribusi tiket kategori kedua −
diskon). Efek realistis = batas atas × `bundle.assumed_max_conversion`.

| Mode | Folder status | Cadangan PostgreSQL |
|---|---|---|
| Nyata | `outputs/bundle` | `bundle` |
| Simulasi | `outputs/simulation_bundle` | `simulation_bundle` |

Lewati di run harian dengan `--no-bundle`.
