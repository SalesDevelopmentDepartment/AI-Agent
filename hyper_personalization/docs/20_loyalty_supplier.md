# Poin loyalty (LOY) dan promo supplier (SUP)

## LOY: poin sebagai pengganti diskon

LOY memberi poin, bukan diskon, kepada pembeli rutin yang mendekati jadwal belinya (targeting sama dengan RPL).
Tujuannya menjaga loyalitas pembeli yang kemungkinan besar tetap membeli, tanpa membakar margin lewat diskon.

| Aspek | Aturan | Konfigurasi |
|---|---|---|
| Target | Pembeli rutin (minimal 4 hari beli setahun) di 0,9–1,5× jarak beli biasanya | `config/loyalty_config.json` |
| Besar poin | Persen dari belanja kategori, dipilih dari yang terkecil yang menjaga margin | `loyalty.point_pct` |
| Biaya | Persen poin × porsi poin yang akhirnya ditukar | `loyalty.redemption_share` (default 0,7) |
| Efek realistis | Batas atas × asumsi porsi terdorong | `loyalty.assumed_max_conversion` |

Payload membawa `benefit = points`; tim App dan loyalty mencatat poin ke akun member, bukan memotong harga.
Sistem poin di App belum tersedia, jadi LOY baru dapat berjalan nyata setelah itu.

## SUP: promo yang didanai supplier

Promo supplier hanya ditampilkan bila lolos gate relevansi yang sama dengan offer internal. Daftar promo dibaca dari
`config/supplier_config.json`:

```json
"supplier": {"promos": [{"promo_id": "SP-1", "supplier": "PT Contoh", "category": "023-FRUIT",
                         "discount_pct": 15, "funded_share": 0.6,
                         "valid_from": "2026-12-01", "valid_to": "2026-12-31"}]}
```

- Margin minimum dan batas atas memakai porsi diskon yang ditanggung PEPITO: `discount_pct × (1 − funded_share)`.
- Target, desain, dan aturan keputusan sama dengan PRM.
- Payload membawa `supplier`, `supplier_promo_id`, dan `funded_share`.
- Selama daftar promo kosong, mesin memutuskan NO_GO dengan alasan "belum ada promo supplier aktif".

## Run harian dan NBA

Keduanya berjalan sebagai langkah `loyalty` dan `supplier` (lewati dengan `--no-loyalty`, `--no-supplier`) dan
mendapat porsi member aktif dari NBA.
