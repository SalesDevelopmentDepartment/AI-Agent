# Audit Data DBWH_8555 untuk Decision Engine

Tanggal audit: 26 November 2026. Akses read-only (`READ UNCOMMITTED`). Hanya query struktur dan
agregat; tidak ada data pribadi per member yang diambil atau disimpan.

## 1. Sumber data yang dipakai mesin

| Kebutuhan mesin | Tabel | Kunci / kolom penting | Status |
|---|---|---|---|
| Transaksi line | `FactSalesTrxNew` (219 jt baris, 2019-11-16 s.d. kemarin) | Clustered `DateKey`; `TrxType` 45=jual, 46=retur; `StoreCode`, `BillNo`, `CARD_NO`, `ItemCode`, `Quantity`, `NetValue`, `WACValue`, `PromoDiscAmt`, `PROMO_LOG_CODE` | ✅ Segar (update harian) |
| COGS | `FactSalesTrxNew.WACValue` | Contribution = `NetValue − WACValue` | ✅ Hampir 100% terisi |
| Member | `RXL_LOYALID_CUSTOMER_MST` (258.900) | `RLICM_CARD_NO` (PK), `RLICM_MOBILE_NO`, `MOBILE_APP_ACTIVATED`, `CARD_TIER_NAME`, `RLICM_STATUS` | ✅ |
| Header bill | `FactSalesHeader` | `MembershipNo`, `BasketSize` | Cadangan |
| Produk | `DimItem` (90.420 SKU) | 7 divisi, 27 group, 99 departemen, 480 class, 1.762 subclass; brand, supplier | ✅ |
| Toko | `DimStore` | 52 toko aktif bertransaksi | ✅ |
| Stok harian | `FactAutoSKUSOHDaily` (sejak 2026-01-01) | `SOH`, `MIN_STOCK`, `MAX_STOCK` per toko-SKU | ✅ Untuk guardrail stockout |
| Promo & campaign | `FactCampaign`, `zzz_tbSddPbiMasterPromo` | Periode, item, tipe promo | Untuk kontaminasi & histori promo |
| Pendanaan vendor | `FactDiscVendor` | Deal vendor per toko | Untuk supplier funding |
| Asosiasi produk | `FactProductAssociationsStore` (8,2 jt) | support, confidence, lift per toko-bulan | Bahan aksi produk pelengkap |
| Voucher | `FactVoucher`, `RXL_LOYALTY_SYNC_VOUCHER_LOG` | Kode, nominal, masa berlaku | Jalur aktivasi yang mungkin |

## 2. Temuan kualitas data

| # | Temuan | Dampak | Penanganan oleh mesin |
|---|---|---|---|
| D1 | **Lubang identitas Mar–Mei 2024 dan Jul 2024**: transaksi dengan kartu hampir 0% | Histori member utuh hanya **Agustus 2024 – sekarang (±27 bulan)** | Window training mulai 2024-08-01; Ramadan 2025 & 2026 tercakup |
| D2 | **`CARD_NO` berisi nomor HP** (awalan `08`/`62`) untuk sebagian transaksi, puncaknya Feb 2026 (64% kartu tidak cocok) | Tanpa perbaikan, histori member terpotong | Identity resolution: kartu → HP dinormalisasi `08…`→`62…`. Feb 2026: 98,7% berhasil dipulihkan |
| D3 | `CREATED_AT` member dan `JOIN_DATE` enrollment berasal dari migrasi (Agustus–November 2026) | Bukan tanggal join yang sebenarnya | Lama keanggotaan dihitung dari transaksi pertama |
| D4 | `GL_MARGIN`, `HPromoDiscAmt`, `DiscAmt`, `HDiscAmt` bernilai 0 | Tidak bisa dipakai | Pakai `NetValue − WACValue` dan `PromoDiscAmt` |
| D5 | Margin `NetValue − WACValue` = **32,8%**; `TotalAmt` ±2,7% di atas `NetValue` | Basis pajak di NetValue perlu dipastikan | Konfirmasi sekali dengan pemilik data; definisi dikunci di mesin |
| D6 | DOB hanya 4.842 member, kota kosong, gender terisi semua (kemungkinan default) | Atribut demografis tidak andal | Mesin hanya memakai perilaku transaksi |
| D7 | **Tidak ditemukan kolom consent marketing** | Eligibility "consent" belum bisa diterapkan | Item legal: apakah aktivasi app = persetujuan komunikasi in-app? |

## 3. Funnel jangkauan (12 bulan: 2025-11-26 s.d. 2026-11-25)

| Kelompok | Member bertransaksi | ≥ 4 trip | ≥ 4 trip & aktif 60 hari | Rata-rata trip/tahun | Net sales | Margin |
|---|---|---|---|---|---|---|
| App aktif | **25.795** | 21.119 | **16.808** | 27,7 | Rp239,1 M | 32,8% |
| Tanpa app | 167.449 | 87.845 | 55.525 | 10,9 | Rp540,8 M | 32,8% |
| Tidak terpetakan | 2.212 | 316 | 9 | 4,4 | Rp3,9 M | — |

- Member menyumbang ±30–39% net sales (bulanan, Agustus 2024 – sekarang).
- **Populasi yang bisa dijangkau mesin (kanal app): ±16,8 ribu member.** Ukurannya mirip asumsi
  ilustratif 15.000 dalam diskusi desain. Jumlah ini juga di bawah 10% member, tetapi menyumbang
  ±31% sales member karena mereka pembeli paling sering.
- 55,5 ribu member aktif tanpa app di luar jangkauan kanal saat ini. Jika kanal lain tanpa biaya
  tersedia (mis. struk digital), mesin dapat memperluas populasi.

## 4. Implikasi desain mesin

1. **Unit kategori**: 99 departemen / 480 class terlalu banyak untuk planner per kategori. Mesin
   memilih kandidat dari departemen dengan kontribusi member terbesar, lalu SKU offer di level class.
2. **Volume**: 12 bulan memuat ±50 juta line. Mesin tidak menarik line mentah. Agregasi dilakukan di
   SQL (account × hari × departemen; bill per account) dan hanya untuk populasi yang relevan.
   Seluruh member tetap diagregasi untuk gate & funnel.
3. **Beban server**: 1 bulan line = ±40 detik scan. Ekstrak inkremental harian (DateKey kemarin)
   ditambah satu backfill awal di luar jam sibuk.
4. **Guardrail stok** dapat langsung memakai `FactAutoSKUSOHDaily`.
5. **Aksi pelengkap** dapat memakai `FactProductAssociationsStore` sebagai baseline. Kualitasnya
   tetap divalidasi dengan backtest.

## 5. Keamanan

- Kredensial tidak disimpan di repo, file, atau memori; helper query membaca password dari
  environment variable sesi.
- Kredensial sudah dibagikan di percakapan, jadi disarankan **mengganti password user `RO`** dan
  menyimpannya di vault/env server mesin.
