# Pengingat beli ulang (RPL)

RPL mengingatkan member membeli ulang kategori rutinnya saat mendekati jadwal beli, **tanpa diskon**. Karena tidak
ada voucher, biaya per member praktis nol; yang diuji adalah apakah pengingat saja menambah pembelian.

## Siapa yang disasar

| Tahap | Aturan | Konfigurasi |
|---|---|---|
| Eligible | Aturan PRM (consent, app aktif, minimal 4 kunjungan, aktif 60 hari, toko menjual SKU kategori) | `config/replenishment_config.json` → `eligibility` |
| Pembeli rutin | Minimal 4 hari beli kategori dalam 12 bulan | `eligibility.min_purchase_days` |
| Jatuh tempo | Hari sejak beli terakhir ÷ jarak beli biasanya: bobot naik dari 0,7×, penuh di 0,9–1,5×, lalu turun cepat | `targeting.overdue_gain` |
| Target (S=1) | 30% skor tertinggi (afinitas × bobot jatuh tempo) | `targeting.top_share` |

## Aksi

Notifikasi pengingat di App (`channel = in_app_notification`, atau push bila TCH memilih push). Payload tetap memakai
format voucher dengan `discount_pct = 0`, dan paket tindakan menyebutnya sebagai pengingat tanpa voucher.

## Gate detektabilitas

Batas atas = (1 − peluang member membeli kategori itu sendiri dalam 14 hari) × kontribusi satu pembelian, tanpa
pengurang diskon. Efek realistis = batas atas × `replenishment.assumed_max_conversion`. Member yang dekat jatuh tempo
memang sering membeli sendiri, jadi batas atasnya bisa kecil walau biayanya nol.

| Mode | Folder status | Cadangan PostgreSQL |
|---|---|---|
| Nyata | `outputs/replenishment` | `replenishment` |
| Simulasi | `outputs/simulation_replenishment` | `simulation_replenishment` |

Lewati di run harian dengan `--no-replenishment`.
