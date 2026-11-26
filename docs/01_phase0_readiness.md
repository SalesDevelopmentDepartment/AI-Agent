# Phase 0 Readiness Assessment

Tujuan: menyiapkan sambungan data dan kanal agar decision engine bisa berjalan. Keputusan
desain (kategori, diskon, desain eksperimen, ukuran sampel, hurdle, target presisi) **tidak**
diambil di sini; mesin menurunkannya sendiri dari data (lihat docs/00_decision_log.md). Gate
data juga diperiksa mesin setiap siklus. Yang dibutuhkan dari manusia hanya: sambungan data,
eksekusi kanal, batas governance, dan dasar hukum pemrosesan.

## 1. Mapping data ke skema kanonik

Ekstrak (read-only, di luar jam sibuk POS) ke CSV dengan kolom pada `hp/domain/sales/transactions.py`:

| Tabel | Sumber yang mungkin | Pemilik | Catatan kritis |
|---|---|---|---|
| lines | POS transaction line | Data Engineer | `net_sales` sudah setelah semua diskon; anonim = `account_id` kosong |
| lines.cogs | ERP / Finance | Finance | Cost per SKU per periode; jika hanya bulanan, catat metodenya |
| lines.supplier_funding | Trade promotion / rebate | Finance + Merchandising | Hanya yang **terealisasi**; catat aturan accrual dan lag |
| accounts | Loyalty / CRM / App | CRM Lead | `household_id` jika satu kartu dipakai bersama |
| accounts.app_active, push, token | App backend | App Engineer | Definisi MAU harus tertulis |
| products | Product master | Merchandising | Kategori harus konsisten |
| store_sku | Assortment aktif | Store Ops | Untuk eligibility toko |

Jalankan:

```
python -m hp phase0 --data <folder_csv> --as-of <YYYY-MM-DD> --config config/pilot_config.json
```

## 2. Gate otomatis

| Gate | Jenis | Threshold awal | Dampak jika gagal |
|---|---|---|---|
| Histori ≥ 24 bulan | warn | 24 | Pilot boleh jalan; tidak boleh klaim pemahaman musiman |
| Ramadan tercakup penuh ≥ 2 | warn | 2 | Sama seperti di atas; jangan jalankan eksperimen saat Ramadan |
| Coverage identitas (porsi sales) | blocker | governance: ≥ 30% | Mesin NO_GO, cek ulang 28 hari kemudian |
| COGS diimputasi (porsi sales) | blocker | governance: ≤ 10% | Mesin NO_GO; primary metric tidak andal |
| Duplikasi line | warn | 0,5% | Perbaiki pipeline ekstraksi |
| Detektabilitas per kategori | blocker per kategori | governance: rasio ≥ 1,0 | Kategori tidak diuji; jika semua gagal, NO_GO |

Gate blocker dievaluasi mesin pada setiap siklus. Detektabilitas menggantikan "N minimum":
mesin menolak kategori jika bahkan efek sebesar seluruh contribution kategori tidak
terdeteksi dengan populasi yang ada.

## 3. Pemeriksaan manual

**Kanal & jangkauan**
- [ ] MAU aplikasi loyalty (definisi tertulis), frekuensi buka aplikasi per bulan
- [ ] Porsi account aktif dengan push opt-in & token valid
- [ ] Kemampuan aplikasi menampilkan offer per account dan mencatat impression
- [ ] Offer impression rate dari kampanye in-app sebelumnya (jika ada)

**POS & voucher**
- [ ] Voucher bisa terikat ke loyalty account dan divalidasi di POS
- [ ] Voucher sekali pakai, maksimal 2 unit
- [ ] Integrasi read-only cukup; tidak ada perubahan alur kasir
- [ ] POS tetap berfungsi saat sistem personalisasi mati (bukan single point of failure)

**Sumber data finansial (sekali, oleh pemilik data)**
- [ ] COGS per SKU tersedia di ekstrak; mesin melaporkan porsi yang diimputasi dan menolak jalan jika > batas governance
- [ ] Supplier funding terealisasi tersedia di ekstrak (jika ada)
- [ ] Batas governance ditinjau sekali (`config/governance.json`); default sudah bisa dipakai

**Legal / privacy (UU PDP No. 27/2022)**
- [ ] Dasar pemrosesan & consent untuk personalisasi penawaran
- [ ] Data tetap di infrastruktur internal; secret HMAC dikelola internal
- [ ] Kebijakan harga dasar tidak dipersonalisasi disetujui

**Kapasitas (Capacity gate)**

| Item | Nilai saat ini | Kebutuhan pilot |
|---|---|---|
| CPU / RAM server analitik | | Demo 4.000 account (±1,4 juta line) selesai ±25 detik di laptop; ukur ulang dengan volume nyata |
| Storage & retensi | | |
| Batch window harian | | |
| Kapasitas tim (orang × jam/minggu) | | |
| Minimal 2 orang per komponen kritis | | |

Keputusan: **Capacity A** (lanjut sesuai scope) / **B** (turunkan scope: batch saja, 1–2 kategori,
baseline saja) / **C** (tunda). Data validation, security, logging eksperimen, monitoring minimum,
backup, dan audit trail tidak boleh dikorbankan.

## 4. Simulasi desain

Dilakukan otomatis oleh mesin setiap siklus (`data_science__category_candidates.csv` di folder
plan). Perintah `python -m hp power` tetap tersedia untuk audit manual.

## 5. Deliverable

1. Ekstrak data terjadwal ke skema kanonik (harian)
2. Penjadwal harian `python -m hp run --data <ekstrak> --as-of <hari ini>`
3. App backend membaca `app_team__*_RESTRICTED.csv` dan menulis `offer_exposure`
4. Keputusan Capacity A/B/C
