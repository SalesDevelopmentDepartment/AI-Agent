# Suite simulasi lengkap: panduan menjalankan di server

Dokumen ini untuk menjalankan simulasi semua mesin dalam semua kondisi di server, lalu membaca hasilnya. Satu perintah
menjalankan 11 skenario berurutan dan menulis laporan verifikasi otomatis.

## Yang disimulasikan

- **Transaksi dasar:** data nyata member App dari PostgreSQL (read-only).
- **Respons member terhadap penawaran:** disimulasikan per skenario.
- **Stok:** stok kosong per tanggal langkah simulasi diambil dari `core.fact_inventory_daily`. Stok bertanggal X dibaca
  sebagai stok awal hari X, dan daftar SKU tersedia di toko juga mengikuti tanggal itu. Riwayat stok tersedia sejak
  1 Jan 2026. Pada tanggal tanpa data stok, AVR tidur.
- **Mesin:** semua mesin aksi aktif ikut berjalan: PRM, WBK, CMP, BND, LOY, SUP, AVR. Bersama mereka berjalan semua
  bagian yang bisa aktif sendiri: NBO, value ledger, PPI, SOW, LCO, MOM, uplift, bandit, dan guardrail.

## Skenario

| Skenario | Kondisi yang diuji | Harapan |
|---|---|---|
| `nol` | Penawaran tidak berefek | Tidak ada kebijakan yang diteruskan |
| `negatif` | Diskon hanya mensubsidi pembelian yang akan terjadi juga | Tidak ada kebijakan yang diteruskan; NBO tidak memilih aksi bernilai positif |
| `pesimis` | Efek setengah, pengiriman lebih buruk | Mesin berjalan |
| `dasar` | Efek sesuai kalibrasi data | Ada peluncuran |
| `optimis` | Efek 1,5x | Ada peluncuran dan kebijakan diteruskan |
| `batas_atas` | Konversi maksimum (uji tekanan) | Ada peluncuran |
| `ekspansi` | Member App 3x dan 4 promo supplier | Ada kebijakan diteruskan; AVR memeriksa stok |
| `ekspansi_antrean` | Seperti ekspansi, urutan antrean NBA berbeda | Ada peluncuran |
| `heterogen` | Seperti ekspansi, member yang jarang membeli merespons 2x, yang hampir pasti membeli 0,5x | NBO bangun; AVR memeriksa stok |
| `jenuh` | Opt-out dan keluhan tinggi | Guardrail atau batas kontak terpicu |
| `gagal_kirim` | 40% gagal kirim, 20% dilihat | Mesin berjalan |

Harapan per skenario diatur di `config/simulation.json` bagian `suite.expect`.

## Dua mode simulasi di server

Skrip `scripts/sim_world_server.ps1` (lihat panduan server untuk Adi) punya dua mode. Keduanya memakai folder terpisah,
jadi tidak saling menimpa.

| Mode | Tujuan | Skenario | Periode | Hasil |
|---|---|---|---|---|
| `proyeksi` (bawaan) | Dunia proyeksi untuk manajemen di UI | 6 skenario di `projection_scenarios` | 2 Des 2026 s.d. 30 Jun 2027, data diproyeksikan | Dikirim ke PostgreSQL dan tampil di UI |
| `suite` | Verifikasi semua mesin dan kondisi | 11 skenario di `suite.scenarios` | 5 Jan s.d. 7 Des 2026, data nyata | Laporan verifikasi; tidak dikirim ke UI |

Mode `semua` menjalankan suite lalu proyeksi dalam satu perintah:
`powershell -ExecutionPolicy Bypass -File .\scripts\sim_world_server.ps1 -Mode semua`.

Mode suite tidak dikirim ke UI karena nama skenarionya sama dengan dunia proyeksi (mis. `dasar`) dan akan menimpanya.
Di mode proyeksi, AVR selalu tidur karena data stok masa depan tidak ada.

## Langkah di server

Jalankan dari folder `hyper_personalization` dengan variabel lingkungan PostgreSQL sudah terisi. Pilih waktu di luar
jam kerja.

1. Jalankan suite (mengambil kode terbaru, menyiapkan data dan riwayat stok, menjalankan 3 skenario sekaligus, lalu
   menyusun laporan):

   ```
   powershell -ExecutionPolicy Bypass -File .\scripts\sim_world_server.ps1 -Mode suite
   ```

2. Bila RAM mendekati habis, hentikan lalu jalankan ulang dengan 2 skenario paralel (`-Parallel 2`).

3. Untuk mengulang sebagian skenario saja, tambahkan `-Scenario`, misalnya `-Scenario heterogen,jenuh`. Laporan
   disusun ulang dari semua skenario yang diminta.

4. Dunia proyeksi untuk UI tetap dijalankan seperti biasa:

   ```
   powershell -ExecutionPolicy Bypass -File .\scripts\sim_world_server.ps1
   ```

Tanpa skrip (berurutan, satu proses), suite juga bisa dijalankan langsung:
`uv run hp sim-suite --assume-app-consent --prepare-only` lalu `uv run hp sim-suite --assume-app-consent --reuse-data`.

Jangan menjalankan tes otomatis di mesin yang sama selama suite berjalan.

## Hasil

- `outputs/sim_suite/management__sim_suite.md`: laporan verifikasi.
- `outputs/sim_suite/sim_suite.json`: data lengkap yang sama, untuk analisis lanjutan.
- `outputs/ops/sim_world_suite_<tanggal_jam>/`: log per skenario (`<skenario>.log` dan `<skenario>.err.log`).
- `outputs/sim_suite_state/<skenario>/`: state setiap mesin per skenario.

Setiap skenario di laporan memuat:

- cek harapan (✓ atau ✗) beserta angkanya;
- jumlah peluncuran, kebijakan yang diteruskan, dan yang dihentikan guardrail;
- ketepatan keputusan dan cakupan CI dibanding efek sebenarnya di dunia simulasi;
- status bagian yang bangun sendiri (NBO, pilihan SKU PPI, pilihan kategori SOW, efek per tahap LCO, MOM, AVR);
- tabel per mesin.

Bila satu skenario gagal, suite tetap lanjut ke skenario berikutnya. Pesan galatnya tercatat di log dan di
`sim_suite.json`. Kirim log dan `sim_suite.json` untuk penelusuran bila ada ✗ yang tidak terduga atau skenario yang gagal.
