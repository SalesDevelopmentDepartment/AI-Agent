# Next Best Action (NBA)

NBA memastikan setiap member hanya menerima satu aksi dalam satu periode, dan membagi member di antara mesin aksi
yang berjalan bersama.

## Versi sekarang: alokasi acak berbobot

Efek setiap mesin per member belum diketahui sebelum ada eksperimen nyata, jadi NBA belum memilih berdasarkan nilai
harapan. Yang dilakukan sekarang:

| Kelompok member | Aturan |
|---|---|
| Mulai menjauh (irisan kunjungan terakhir 30–60 hari, lewat ≥ 1,5× jarak kunjungan khas) | Arbitrase WBK, lihat `docs/11_winback.md` |
| Member aktif | Dialokasikan acak ke satu mesin aksi (PRM, RPL, LOY, CMP, DSC, BND, SUP) dengan bobot `nba.weights` |
| Global holdout | Tidak pernah menerima aksi personal (tidak berubah) |

- Alokasi memakai HMAC dari ID member dan nomor periode (`nba.period_days`, default 91 hari). Selama satu periode
  alokasi member tetap; periode berikutnya diacak ulang.
- Bobot dinormalisasi ulang ke mesin yang benar-benar berjalan. Bila CMP dimatikan, bagiannya dibagi ke mesin lain.
- Setiap eksperimen menyimpan `nba_allocation.json`: mesin, periode, porsi setiap mesin, dan propensitas member masuk
  mesin itu. Data ini dipakai untuk evaluasi off-policy saat NBA beralih ke pemilihan berbasis nilai.
- NBA hanya aktif bila lebih dari satu mesin aksi berjalan bersama. `sim-proof` dan mesin yang berjalan sendiri tidak
  terpengaruh.

## Dampak pada eksperimen

Setiap mesin kini menguji di sebagian populasi member aktif, bukan seluruhnya. Mesin tidak perlu saling menunggu,
tetapi populasi yang lebih kecil membuat MDE lebih besar. Keseimbangan antara jumlah mesin paralel dan kemampuan
membuktikan efek adalah parameter yang disetel pada tahap fine-tuning (`nba.weights`).

## Konfigurasi

```json
"nba": {"enabled": true, "period_days": 91,
        "weights": {"promotion": 0.25, "replenishment": 0.2, "loyalty": 0.1, "complement": 0.15,
                    "discovery": 0.15, "bundle": 0.15, "supplier": 0.1}}
```
