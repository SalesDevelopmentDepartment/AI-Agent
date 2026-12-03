# Mesin discovery (DSC)

DSC mengenalkan kategori yang belum pernah dibeli member, tetapi sering dibeli oleh member dengan pola belanja
serupa. Contohnya, member yang rutin membeli kopi dan susu tetapi belum pernah membeli roti, sementara banyak pembeli
kopi dan susu lain juga membeli roti. Seperti mesin lain, DSC berjalan sebagai eksperimen terkontrol.

## Cara memilih

| Tahap | Aturan | Konfigurasi |
|---|---|---|
| Kemiripan kategori | Kosinus antar kategori dari member yang membeli keduanya dalam 12 bulan | `targeting.affinity_lookback_days` |
| Skor member | Porsi belanja member di setiap kategori × kemiripan kategori itu dengan kategori tujuan | - |
| Eligible | Aturan PRM (consent, app aktif, minimal 4 kunjungan, aktif 60 hari, toko menjual SKU tujuan) | `config/discovery_config.json` → `eligibility` |
| Belum membeli | Porsi belanja kategori tujuan dalam 12 bulan paling banyak `max_category_share` (default 0) | `eligibility.max_category_share` |
| Target (S=1) | 30% skor tertinggi | `targeting.top_share` |

Kandidat adalah kategori dengan kontribusi terbesar (`max_candidate_categories`), sama seperti PRM.

## Gate detektabilitas

Target belum pernah membeli kategori tujuan, jadi efek realistis memakai batas atas voucher (setiap target membeli
sekali) dikali `discovery.assumed_max_conversion` (default 1,0), sama seperti CMP. Efek discovery biasanya kecil,
sehingga kemungkinan besar banyak kategori berstatus "tidak terdeteksi". Itu keputusan yang benar, bukan kegagalan
mesin.

## Berjalan bersama mesin lain

Sama dengan CMP: kunci kontak dibagi lintas mesin, dan DSC hanya berjalan paralel dengan PRM bila
`contact_policy.experiment_slots` lebih dari 1.

| Mode | Folder status | Cadangan PostgreSQL |
|---|---|---|
| Nyata | `outputs/discovery` | `discovery` |
| Simulasi | `outputs/simulation_discovery` | `simulation_discovery` |

Lewati di run harian dengan `--no-discovery`.
