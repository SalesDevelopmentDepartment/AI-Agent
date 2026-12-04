# Rencana Dunia Simulasi

Status: Tahap 0–5 dan mode presentasi dibangun pada 2026-12-03. Fine-tuning (Tahap 6) dikerjakan setelah rekam
jejak dunia simulasi tersedia.

## Cara memakai

| Kebutuhan | Perintah |
|---|---|
| Membangun rekam jejak dari histori (semua mesin, per minggu) | `uv run hp sim-world-replay --assume-app-consent --start 2026-06-01 --end 2026-12-02 --scenario dasar --scenario pesimis --scenario optimis --scenario nol` |
| Dunia proyeksi: data nyata lalu proyeksi belanja member ke depan (dipakai untuk management) | `uv run hp sim-world-replay --assume-app-consent --start 2026-12-02 --end 2027-06-30 --project-until 2027-06-30 --scenario dasar` |
| Run harian simulasi (read model diperbarui otomatis) | `uv run hp daily --simulate dasar --assume-app-consent` |
| Menyusun ulang read model dari run harian | `uv run hp sim-world-build` |
| Pembanding strategi promosi (dipakai halaman Skenario) | `uv run hp sim-proof --assume-app-consent` |
| Membuka UI | `uv run hp ui --assume-app-consent`, menu **Dunia Simulasi** |

Hasil mesin waktu ada di `outputs/sim_world_state/<skenario>/`, read model UI di `outputs/sim_world/<skenario>/`.
Run harian menyalin read model ke PostgreSQL (mirror `sim_world`) sehingga UI bersama dengan `--state-from-pg` ikut
memperbaruinya.

## Yang dibangun

| Tahap | Tempat |
|---|---|
| 0. Kebenaran | `hp/domain/simulation/truth.py`, file `simulation__truth_RESTRICTED.csv`, tes penjaga di `tests/test_sim_world.py` |
| 1. Dunia lengkap | `hp/domain/simulation/pressure.py` (kelelahan, opt-out, komplain), `simulation_service.simulate_world` (semua mesin sekaligus, waktu dilihat), `SimFeedback` untuk guardrail, consent diperbarui dari opt-out, dana supplier di transaksi rekaan |
| 2. Mesin waktu dan buku besar | `hp/application/sim_world/time_machine.py`, `hp/domain/simulation/ledger.py`, `hp sim-world-replay` |
| 3. Read model dan API | `hp/application/sim_world/read_model.py`, `measured.py`, `journeys.py`, `narrative.py`, `hp/interfaces/web/sim_world_view.py` (`/api/sim/*`) |
| 4–5. UI | `static/js/sim_world/*`: ringkasan uang, putar ulang, di dalam mesin, perjalanan member, kebenaran vs taksiran, skenario dan asumsi, saat tersambung nanti, mode presentasi |

Parameter kelelahan dan opt-out per skenario (default di `pressure.DEFAULTS`, dapat diisi di
`config/simulation.json`): `pressure_window_days`, `fatigue_view_decay`, `optout_base`, `optout_per_contact`,
`complaint_share`.

## 1. Tujuan

Management perlu melihat cara mesin bekerja dan menghasilkan uang ketika nanti tersambung ke App dan POS, sebelum
sambungan itu ada. Untuk itu dibangun **Dunia Simulasi** dengan pembagian sebagai berikut:

- Yang **nyata**: data transaksi, member, produk, dan stok dari DBWH, serta semua mesin dengan kode produksi yang sama.
- Yang **rekaan**: App (pengiriman, notifikasi dilihat, opt-out), POS (redeem voucher, poin, bundle), dan respons
  member terhadap penawaran.
- Hasilnya ditampilkan di UI khusus. Di sana management dapat memutar ulang hari demi hari dan melihat alurnya:
  keputusan mesin, voucher, respons member, uang, lalu bukti.

Klaim yang boleh disampaikan ke management: *dengan asumsi perilaku member yang dikalibrasi dari histori promo
PEPITO, mesin menghasilkan kontribusi bersih sekian (rentang pesimis sampai optimis), dan mesin mampu mengukur serta
menghentikan program yang tidak menguntungkan.* Yang tidak boleh diklaim: "mesin pasti menghasilkan Rp X".

## 2. Prinsip

1. **Mesin tidak tahu dirinya disimulasikan.** Mesin berjalan di jalur kode produksi. Hanya sumber data dari luar
   (App dan POS) yang diganti versi rekaan. Ketika integrasi nanti tersedia, cukup sumbernya yang ditukar.
2. **Kebenaran terpisah dari taksiran.** Dunia simulasi mencatat efek sebenarnya per voucher di file kebenaran.
   Mesin tidak pernah membaca file itu, dan ada tes yang menjaganya. UI membandingkan keduanya. Perbandingan inilah
   bukti bahwa cara ukur mesin benar.
3. **Selalu berupa rentang, dengan skenario nol.** Setiap angka uang ditampilkan dengan rentang skenario. Skenario
   "efek nol" wajib ada untuk menunjukkan bahwa mesin tidak mengarang keuntungan: di skenario ini mesin harus
   menghentikan program.
4. **Label SIMULASI di semua tempat.** Label ada di setiap halaman, laporan, dan file. Paket `outputs/simulation*`
   tidak pernah dikirim ke member.
5. **Tanpa PII.** Member ditampilkan sebagai pseudonim dan segmen. Tidak ada nama, nomor HP, atau ID asli.
6. **Bisa diulang.** Seed yang sama menghasilkan dunia yang sama. Angka yang ditunjukkan ke management dapat
   direproduksi.

## 3. Yang sudah ada

| Komponen | Tempat | Catatan |
|---|---|---|
| Dunia rekaan di atas transaksi nyata | `hp/application/simulation_service.py` (`SimulatedWorld`) | Menyuntikkan transaksi `SIM\|` sehingga mesin berjalan tanpa perubahan |
| App dan POS rekaan dasar | `SimRedemption`, `SimExposureEvents`, `SimDelivery` | Terkirim, dilihat, redeem |
| Respons per jenis program | `hp/domain/simulation/programs.py`, `response.py` | Diskon, pengingat, poin, bundle, jadwal personal |
| Kalibrasi dari histori promo | `hp/domain/simulation/calibration.py`, `hp sim-calibrate` | Slope respons per kategori |
| Skenario | `config/simulation.json` | nol, pesimis, dasar, optimis, batas_atas |
| Run harian semua mesin di satu dunia | `hp daily --simulate dasar` | State per mesin di `outputs/simulation*` |
| Laporan bukti | `hp sim-proof` | PRM, WBK, CMP, DSC; strategi pembanding, akurasi keputusan, uji deteksi |
| Halaman bukti di UI | `engines/promotion/proof.js` | Hanya untuk PRM |

Kekurangan utama:

- Belum ada **mesin waktu** untuk semua mesin. Rekam jejak hanya tumbuh satu hari per hari nyata.
- Belum ada **buku besar uang** lintas mesin. Data uang masih tersebar per mesin.
- Belum ada **file kebenaran**.
- Opt-out, komplain, kanal dan jam, poin, dan dana supplier belum direkam.
- UI belum menampilkan dunia simulasi secara utuh.

## 4. Arsitektur

```
DBWH (nyata) ──> Dataset ──> Mesin (kode produksi, semua program)
                                   │ payload voucher
                                   v
                    ┌──────── Dunia Simulasi ────────┐
                    │ App rekaan   : kirim, lihat, opt-out, kanal, jam
                    │ Member rekaan: respons per program (terkalibrasi)
                    │ POS rekaan   : redeem per promo_id, poin, bundle, dana supplier
                    │ File kebenaran (tidak dibaca mesin)
                    └────────────────────────────────┘
                                   │ transaksi SIM| + event rekaan
                                   v
                     Mesin mengevaluasi (holdout, CUPED, gate)
                                   │
                                   v
              Buku besar uang ──> Read model harian ──> API ──> UI Dunia Simulasi
```

Penempatan menurut Clean Architecture:

- `hp/domain/simulation/`: aturan dunia, yaitu respons, kelelahan kontak, opt-out, poin, bundle, dan kebenaran.
- `hp/application/sim_world/`: orkestrasi mesin waktu, buku besar uang, dan read model.
- `hp/infrastructure/simulation/`: penyimpanan file dan PG.
- `hp/interfaces/cli/` untuk perintah, `hp/interfaces/web/sim_world_view.py` untuk API, dan
  `static/js/sim_world/` untuk UI.

## 5. Tahapan

### Tahap 0: Kontrak dan kebenaran

- Skema **file kebenaran** `simulation__truth_RESTRICTED.csv` dengan satu baris per voucher. Kolomnya: program,
  experiment_id, arm, pseudonim member, segmen, terkirim, dilihat, redeem, inkremental, biaya diskon, biaya kanal,
  biaya poin, dana supplier, tambahan penjualan, tambahan kontribusi, dan efek kontribusi bersih sebenarnya.
- Tes penjaga: tidak ada modul mesin (`hp/application/engine`, planner, evaluasi) yang membaca file kebenaran.
- Pseudonim member dibuat dengan HMAC terpisah khusus UI, sehingga tidak bisa dibalik ke ID asli.

Selesai bila: file kebenaran ditulis pada `hp daily --simulate` dan tes penjaga lulus.

### Tahap 1: Melengkapi dunia

| Bagian | Yang dibangun | Dipakai oleh |
|---|---|---|
| App rekaan: kanal dan jam | Waktu lihat mengikuti jam kirim dari TCH dan kebiasaan jam belanja member. Kanal push dibatasi cap | TCH, EXP |
| App rekaan: opt-out dan komplain | Peluang opt-out naik dengan frekuensi kontak 28 hari (kurva dari `fatigue.py`). Member yang opt-out keluar dari audiens berikutnya | CPL, PRV, GRD |
| Kelelahan lintas mesin | Respons turun bila member menerima beberapa penawaran berdekatan dari mesin berbeda | NBA, CPL |
| POS rekaan: promo_id per lengan | Redeem tercatat per `promo_id` dan per lengan (voucher, message_only, poin) | FAI, EXP, WBK, LOY |
| POS rekaan: poin | Buku poin per member: poin diberikan, poin ditukar, biaya poin | LOY |
| POS rekaan: bundle | Aturan harga paket di kasir rekaan; redeem hanya bila kedua SKU dibeli | BND |
| POS rekaan: dana supplier | Sebagian biaya diskon ditanggung supplier sesuai `funded_share` | SUP |
| Stok | Redeem gagal bila SKU tidak tersedia di toko utama (data stok nyata, jika ada) | BIA, RPL, GRD |

Parameter baru dimasukkan ke `config/simulation.json` per skenario. Kalibrasi diperluas per jenis program bila
histori mendukung. Bila tidak, dipakai nilai konservatif yang dicatat sebagai asumsi.

Selesai bila: semua mesin aksi menghasilkan baris kebenaran, dan skenario `nol` memberi efek sebenarnya sama dengan
nol untuk semua program.

### Tahap 2: Mesin waktu dan buku besar uang

- `hp sim-replay` diperluas ke **semua mesin sekaligus**, dengan `--start` dan `--end` di atas data nyata 6–12 bulan
  terakhir. Hasilnya rekam jejak "seandainya mesin sudah live sejak Juni".
  - Checkpoint per hari agar bisa dilanjutkan bila terhenti.
  - Dataset dimuat sekali lalu dipotong per hari, supaya beban PC rendah.
  - Bisa dijalankan malam hari dan per skenario.
- **Buku besar uang** harian per mesin dan per eksperimen, berisi:
  - biaya: diskon, kanal, poin, dikurangi dana supplier;
  - tambahan penjualan dan tambahan kontribusi;
  - kontribusi bersih;
  - dalam dua versi: *diukur mesin* (dengan selang kepercayaan) dan *sebenarnya*.
- **Pembanding portofolio** pada periode yang sama:
  - tanpa mesin (nol);
  - promo massal dengan diskon sama untuk semua;
  - promo acak;
  - mesin.

  Logika ini sudah ada di `sim-proof` dan tinggal dipakai lintas mesin.
- **Keputusan mesin** per hari: GO, NO_GO, STOP, atau SCALE beserta alasannya. Keputusan dinilai benar atau salah
  terhadap kebenaran.

Selesai bila: replay 6 bulan untuk skenario dasar selesai dalam satu malam, total buku besar sama dengan jumlah baris
kebenaran, dan hasilnya bisa direproduksi dengan seed yang sama.

### Tahap 3: Read model dan API

- Setelah setiap hari simulasi, ditulis ringkasan JSON siap tampil `outputs/sim_world/<skenario>/<tanggal>.json`,
  ditambah indeks lini masa. UI tidak menghitung ulang, sehingga tetap cepat.
- Isi per hari:
  - KPI portofolio;
  - corong per mesin: dikirim, terkirim, dilihat, redeem, inkremental;
  - keputusan mesin;
  - uang per mesin;
  - 20 contoh perjalanan member (pseudonim);
  - peristiwa penting seperti "WBK dihentikan karena batas atas di bawah MDE".
- Endpoint:
  - `/api/sim/scenarios`
  - `/api/sim/timeline?scenario=`
  - `/api/sim/day?scenario=&date=`
  - `/api/sim/member?scenario=&pid=`
  - `/api/sim/truth-vs-measured?scenario=`
- Cadangan ke PG (`ml_stg`) agar UI bersama bisa memakai `--state-from-pg` seperti sekarang.

### Tahap 4: UI Dunia Simulasi (inti)

Bagian baru di menu utama UI, berlabel **SIMULASI**. Tampilannya flat sesuai `tokens.css`: tanpa gradien, tanpa
bayangan, dan tanpa garis aksen satu sisi.

1. **Ringkasan uang** (halaman pertama)
   - KPI: kontribusi bersih kumulatif, biaya promosi, rasio hasil per rupiah biaya, member dijangkau, dan program
     yang dihentikan mesin.
   - Grafik garis kontribusi bersih kumulatif mesin dibanding promo massal dan tanpa mesin, dengan pita rentang
     pesimis sampai optimis.
   - Batang kontribusi per mesin.
   - Satu kalimat kesimpulan yang dihasilkan dari data.
2. **Putar ulang hari demi hari**
   - Penggeser tanggal dengan tombol putar, jeda, dan kecepatan.
   - Diagram alur Data → Mesin → App → Member → POS → Evaluasi, dengan angka di setiap tahap untuk tanggal terpilih.
   - Panel peristiwa hari itu: mesin memilih kategori apa, berapa voucher, dan program mana yang dihentikan atau
     diperbesar.
3. **Di dalam mesin**
   - Per mesin: kenapa kategori dan audiens ini dipilih, berapa yang lolos gate, dan bagaimana NBA membagi member
     antar-mesin.
   - Halaman program yang sudah ada dipakai ulang.
4. **Perjalanan member**
   - Pilih contoh member (pseudonim, segmen).
   - Lini masa berisi:
     - skor dan alasan terpilih;
     - penawaran yang diterima dari mesin mana;
     - waktu dilihat;
     - apakah berbelanja dan apakah pembelian itu karena voucher atau memang akan dibeli;
     - dampaknya ke uang.

   Halaman ini paling mudah dipahami management.

### Tahap 5: UI kredibilitas

5. **Kebenaran vs taksiran**
   - Efek yang diukur mesin (dengan selang kepercayaan) dibanding efek sebenarnya, per eksperimen.
   - Akurasi keputusan: berapa program buruk yang dihentikan dan berapa program baik yang diperbesar.
6. **Skenario dan asumsi**
   - Pilihan skenario nol, pesimis, dasar, dan optimis. Semua halaman ikut berubah.
   - Tabel asumsi beserta sumbernya: kalibrasi histori atau nilai konservatif.
   - Skenario nol ditonjolkan: "bila promo tidak berefek, mesin menghentikannya dan kerugian dibatasi Rp X".
7. **Saat tersambung nanti**
   - Untuk setiap bagian rekaan, tunjukkan sumber nyata yang akan menggantikannya. Contoh: App rekaan diganti App
     vendor sesuai docs/12, redeem rekaan diganti POS dengan promo_id.
   - Halaman ini menjelaskan bahwa mesinnya tidak berubah, hanya sumbernya.

### Tahap 6: Fine-tuning dan presentasi

- Parameter mesin (diskon, porsi target, plafon, kebijakan kontak) disetel di dunia simulasi dengan
  `hp learn-policy`. Hasil sebelum dan sesudah ditampilkan.
- **Mode presentasi**: layar penuh, putar ulang otomatis, angka besar, dan urutan halaman yang sudah ditentukan.
- Uji coba presentasi internal sebelum ke management. Cek bahwa setiap angka bisa dijelaskan dan direproduksi.

## 6. Urutan dan ukuran

| Tahap | Isi | Ukuran relatif | Bergantung pada |
|---|---|---|---|
| 0 | Kontrak dan kebenaran | Kecil | Tidak ada |
| 1 | Melengkapi dunia | Besar | 0 |
| 2 | Mesin waktu dan buku besar | Besar | 0, 1 |
| 3 | Read model dan API | Sedang | 2 |
| 4 | UI inti | Besar | 3 |
| 5 | UI kredibilitas | Sedang | 3 |
| 6 | Fine-tuning dan presentasi | Sedang | 4, 5 |

Tahap 4 bisa dimulai dengan data dari PRM, WBK, CMP, dan DSC sambil Tahap 1 melengkapi mesin lain. Dengan begitu
UI bisa diperlihatkan lebih awal.

## 7. Validasi

- **Skenario nol**: kontribusi bersih sebenarnya sama dengan nol dikurangi biaya, dan mesin menghentikan program
  dalam waktu yang diharapkan.
- **Kalibrasi**: tingkat redeem rekaan pada skenario dasar berada dalam rentang tingkat redeem promo historis
  PEPITO.
- **Konsistensi**: total buku besar sama dengan jumlah file kebenaran. Taksiran mesin berada di sekitar kebenaran
  dan mencakupnya sesuai tingkat kepercayaan pada banyak seed.
- **Reproduksi**: seed sama menghasilkan angka sama.
- **Penjaga**: tes bahwa mesin tidak membaca kebenaran, tes tanpa PII di API, dan tes label SIMULASI di setiap
  respons API.

## 8. Risiko

| Risiko | Penanganan |
|---|---|
| Management menganggap uang simulasi sebagai uang nyata | Label SIMULASI, angka selalu berupa rentang, skenario nol ditonjolkan, dan kalimat klaim di bagian 1 |
| Asumsi terlalu optimis | Kalibrasi dari histori. Angka utama memakai skenario dasar, dan skenario pesimis selalu terlihat |
| Replay berat untuk PC | Dataset dimuat sekali, checkpoint, dijalankan malam hari, read model dihitung sekali |
| File melebihi 500 baris | Modul dipecah per bagian dunia dan per halaman UI |
| Kebocoran kebenaran ke mesin | Tes penjaga di Tahap 0 |
