# Mesin pelengkap (CMP)

CMP menawarkan kategori yang sering dibeli bersama kategori yang sudah rutin dibeli member. Contohnya, pembeli rutin
roti yang jarang membeli selai diberi voucher selai. Seperti PRM dan WBK, CMP berjalan sebagai eksperimen
terkontrol dan hanya diteruskan bila terbukti menambah kontribusi bersih.

## Kandidat: pasangan kategori

- Dihitung dari keranjang transaksi 12 bulan terakhir di antara kategori dengan kontribusi terbesar.
- **Lift** = seberapa sering dua kategori ada di keranjang yang sama, dibanding bila keduanya independen. Pasangan
  dengan lift di bawah `complement.min_lift` atau support di bawah `complement.min_support` diabaikan.
- Untuk setiap kategori pelengkap diambil satu jangkar dengan lift tertinggi, paling banyak
  `complement.max_pairs` pasangan.

## Siapa yang disasar

| Tahap | Aturan | Konfigurasi |
|---|---|---|
| Eligible | Aturan PRM (consent, app aktif, minimal 4 kunjungan, aktif 60 hari, toko menjual SKU pelengkap) | `config/complement_config.json` → `eligibility` |
| Jangkar | Membeli kategori jangkar dalam 90 hari terakhir | `eligibility.anchor_days` |
| Pelengkap | Porsi belanja kategori pelengkap paling banyak 2% | `eligibility.max_complement_share` |
| Target (S=1) | 30% skor tertinggi: porsi belanja jangkar × ruang yang masih kosong di pelengkap | `targeting.top_share` |

## Gate detektabilitas

Target CMP belum membeli kategori pelengkap, sehingga kontribusi kategorinya mendekati nol dan asumsi "kontribusi
kategori naik sekian persen" tidak bermakna. Efek realistis CMP karena itu langsung memakai batas atas voucher
(setiap target yang tadinya tidak akan membeli ternyata membeli sekali) dikali `complement.assumed_max_conversion`
(default 1,0).

## Berjalan bersama mesin lain

- CMP, PRM, dan WBK saling membaca kunci kontak. Satu member hanya berada di satu eksperimen.
- Eksperimen PRM mengacak seluruh member aktif yang eligible, termasuk pembanding. Dengan
  `contact_policy.experiment_slots = 1`, CMP baru bisa berjalan setelah eksperimen PRM selesai. Dengan lebih dari
  satu slot, populasi dibagi berbasis HMAC dan setiap mesin memakai slot yang belum dipakai mesin lain.
- Jumlah slot adalah parameter yang akan disetel pada tahap fine-tuning.

## Folder dan cadangan

| Mode | Folder status | Cadangan PostgreSQL |
|---|---|---|
| Nyata | `outputs/complement` | `complement` |
| Simulasi | `outputs/simulation_complement` | `simulation_complement` |

Lewati di run harian dengan `--no-complement`.
