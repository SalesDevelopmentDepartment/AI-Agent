# Mesin win-back (WBK)

WBK mengenali member yang mulai menjauh lalu menguji voucher belanja sebagai eksperimen terkontrol. Voucher hanya
diteruskan ke produksi jika terbukti menambah kontribusi bersih. Metodologi eksperimennya sama dengan PRM.

## Siapa yang disasar

| Tahap | Aturan | Konfigurasi |
|---|---|---|
| Eligible | Consent dan app aktif, minimal 4 kunjungan dalam 12 bulan, kunjungan terakhir 30–180 hari lalu | `config/winback_config.json` → `eligibility` |
| Prioritas | Skor = seberapa jauh member melewati jarak kunjungan khasnya × nilai kontribusi 12 bulan | `targeting.overdue_gain`, `targeting.top_share` |
| Target (S=1) | 30% skor tertinggi di antara member eligible | `targeting.top_share` |

Jarak kunjungan khas dihitung per member dari median jarak antarhari belanja. Angka ini ditarik ke median populasi
bila riwayat member pendek. Member yang baru melewati jarak kunjungannya sedikit belum diprioritaskan. Member yang
sudah sangat lama tidak datang juga diturunkan prioritasnya, karena peluang kembalinya kecil.

## Penawaran

- Voucher belanja semua kategori, sekali pakai.
- Diskon terkecil dari `winback.allowed_discount_pct` di `config/governance.json` yang tetap menjaga margin minimum
  toko setelah diskon.
- Potongan dibatasi `winback.max_discount_rp`.

## Keputusan

- **Ukuran hasil:** kontribusi bersih seluruh belanja per member selama masa voucher ditambah periode sesudahnya,
  sama dengan PRM.
- **Gate detektabilitas:** efek realistis = `winback.assumed_max_lift` × kontribusi member target pada periode yang
  sama di tahun data, dibatasi batas atas efek voucher (lihat decision log 2026-12-02). Eksperimen hanya diluncurkan bila efek ini setidaknya sebesar efek terkecil yang dapat
  dideteksi (MDE).
- **Aturan stop, scale, dan redesign** sama dengan PRM, yaitu dua tahap O'Brien-Fleming.
- **Guardrail:** guardrail stok tidak berlaku karena voucher tidak terikat SKU. Guardrail opt-out dan komplain tetap
  berjalan.

## Hubungan dengan PRM

PRM dan WBK berjalan berdampingan di run harian. Setiap mesin membaca buku kontak dan eksperimen aktif mesin lain
sebelum memilih member. Dengan begitu satu member hanya menerima satu aksi dalam satu waktu, dan batas frekuensi
penawaran berlaku lintas mesin. Populasi kedua mesin hampir tidak beririsan: PRM menyasar member aktif, WBK menyasar
member yang mulai menjauh.

Irisannya (kunjungan terakhir 30–60 hari) dibagi dengan aturan arbitrase yang ditetapkan sebelum randomisasi:
member yang sudah melewati jarak kunjungan khasnya minimal 1,5× dialokasikan ke WBK, sisanya ke PRM. Dengan begitu
hasil eksperimen tidak bergantung pada mesin mana yang berjalan lebih dulu. Batasnya diatur di blok `arbitration`
di `config/governance.json`, dan aturan ini hanya aktif saat kedua mesin berjalan bersama.

## Folder dan cadangan

| Mode | Folder status | Cadangan PostgreSQL |
|---|---|---|
| Nyata | `outputs/winback` | `winback` |
| Simulasi | `outputs/simulation_winback` | `simulation_winback` |

## Pembuktian

`sim-proof` menjalankan WBK di titik mulai yang sama dengan PRM dan melaporkannya di bagian tersendiri. Strategi
pembanding memakai populasi WBK: promo massal ke semua member yang mulai menjauh, promo acak, dan target mesin tanpa
uji. Respons memakai kemiringan gabungan dari kalibrasi promo, karena voucher tidak terikat kategori. Untuk laporan
tanpa WBK, tambahkan `--no-winback`.

## Tampilan di UI

WBK tampil sebagai mesin aktif kedua di platform UI, dengan empat tab:

| Tab | Isi |
|---|---|
| Ringkasan | Rekomendasi mesin, jumlah member yang mulai menjauh dan target, rasio batas atas terhadap MDE, alur keputusan |
| Audiens | Corong eligibility, sebaran hari sejak kunjungan terakhir, cara skor prioritas dihitung |
| Evaluasi diskon | Efek realistis, batas atas, dan MDE per tingkat diskon, beserta alasan mesin |
| Riwayat | Status mesin dan folder hasil dari `outputs/simulation_winback` (`--sim-winback-state`) |

Data transaksi dipakai bersama mesin promosi, jadi tidak dimuat dua kali. Matikan dengan `hp ui --no-winback`.

## Belum dibangun

- Intervensi tanpa diskon (notifikasi saja) sebagai pembanding.
