# Decision Log — PEPITO Hyper-Personalization

Status: dikunci 26 November 2026. Dokumen ini menggantikan bagian yang bertentangan di
*Hyper_Personalization_Retail_Strategy_ML_AI_PEPITO_Internal_Development.docx* (v1.1).
Perubahan atas keputusan di bawah wajib dicatat di bagian Riwayat beserta alasannya.

## Model operasi: mesin memutuskan, tim mengeksekusi

| Siapa | Peran |
|---|---|
| **Mesin** (`uv run hp run`, terjadwal harian) | Memilih kategori, diskon, penerima, desain eksperimen, ukuran sampel, jendela waktu, kapan evaluasi, dan keputusan scale/redesign/stop; menjalankan rollout produksi dan memilih eksperimen berikutnya |
| **Tim** | Mengeksekusi paket tindakan yang ditulis mesin: App (tayangkan offer & Buy It Again, catat exposure), POS/IT (validasi voucher), Store Ops (stok), Finance (catat eksposur), Marketing/CRM (jangan kontaminasi kanal lain) |
| **Governance** (`config/governance.json`, ditetapkan sekali) | Batas yang tidak boleh dilampaui mesin: diskon yang diizinkan, margin floor, plafon liability, unit per voucher, holdout global, guardrail. Semua punya default; mesin tidak berhenti karena menunggu orang |

Batas kebijakan sengaja tidak diputuskan mesin. Mesin yang menetapkan batas untuk dirinya
sendiri tidak punya kontrol. Di dalam batas itu, semua keputusan otomatis dan tercatat
(`engine_state.json` + laporan per siklus).

## Prinsip

| # | Prinsip | Arti operasional |
|---|---|---|
| P1 | Internal development only | Tidak ada SaaS berbayar, subscription, outsourcing, atau pembelian hardware. Open-source self-hosted boleh untuk infrastruktur generik |
| P2 | Data first | Gate data otomatis (coverage identitas, imputasi COGS) sebelum mesin boleh meluncurkan apa pun |
| P3 | Experiment first | Policy baru masuk produksi hanya setelah eksperimen terkontrol membuktikan efek |
| P4 | Baseline first | Model kompleks wajib mengalahkan baseline; berlaku juga untuk infrastruktur |
| P5 | Customer-centric | Relevansi minimum tidak dikalahkan pendanaan supplier; harga dasar tidak dipersonalisasi |
| P6 | Profitability with evidence | Keputusan berbasis incremental net contribution, bukan akurasi atau redemption |
| P7 | Capacity-constrained | Jika kapasitas tidak cukup, scope diturunkan eksplisit |

## Bagaimana mesin menurunkan parameter (tidak ada input manual)

| Parameter | Diturunkan dari |
|---|---|
| Kategori offer | Rasio detektabilitas tertinggi: contribution kategori per account S=1 dalam satu window ÷ MDE theta_H, dibatasi batas atas efek voucher (sejak 2026-12-02). Kategori dengan rasio < batas governance tidak diuji |
| Diskon | Level terkecil yang diizinkan governance dan menjaga margin ≥ floor; level lain dicoba jika hasilnya REDESIGN |
| Desain | MDE theta_H terkecil dalam plafon liability; jika selisih ≤ 5%, presisi delta_HL terbaik |
| Hurdle | `required_net_return_per_account_rp` (default 0 = break-even, karena Y sudah net diskon & biaya) |
| Efek minimum yang berarti (MEI) | MDE theta_H rencana |
| Target lebar CI | SE rencana × z_final × precision_tolerance |
| Post window | P75 interval pembelian kategori, dibulatkan ke minggu, 14–56 hari |
| Winsor cap (sensitivity) | P99 outcome historis, dikunci saat perencanaan |
| Jadwal | Ditunda otomatis jika outcome window beririsan dengan Ramadan |

## Metodologi eksperimen (terkunci)

| Komponen | Keputusan |
|---|---|
| Primary estimand | theta_H_net = tau_H − E[K \| Z=1, S=1], ITT, Y = contribution seluruh basket |
| Key secondary | delta_HL = tau_H − tau_L dengan gatekeeping hierarkis |
| Sequential | 2 cohort: cohort 1 = interim (z 2,797), cohort 2 diluncurkan hanya jika belum konklusif, final gabungan (z 1,977) |
| Varians | CUPED per strata; winsorizing hanya sensitivity |
| Targeting | Score & S dihitung untuk semua eligible sebelum randomisasi, dibekukan |
| Voucher | Terikat account, sekali pakai, maksimal 2 unit |
| Produksi | Setelah SCALE_UP: rollout tiap 14 hari ke S=1 dengan global holdout 10% permanen |

## Aturan keputusan mesin

| Kondisi CI 95% theta_H_net | Keputusan | Tindakan mesin berikutnya |
|---|---|---|
| Guardrail dilanggar | SUSPEND_GUARDRAIL | Kategori dikeluarkan |
| Batas bawah > 0 dan estimasi ≥ hurdle | SCALE_UP_CONTROLLED | Masuk produksi + holdout; uji kategori lain |
| Batas bawah > 0 dan estimasi < hurdle | REDESIGN_BELOW_HURDLE | Kombinasi kategori/diskon dikeluarkan; coba level lain |
| Batas atas < 0 | STOP_NEGATIVE | Kategori dikeluarkan |
| Mencakup 0 dan batas atas < hurdle + MEI | STOP_NEGLIGIBLE | Kategori dikeluarkan |
| Mencakup 0 dan batas atas ≥ hurdle + MEI | UNDERPOWERED | Eksperimen baru terpisah (maks 1 kali), lalu dikeluarkan |

## Riwayat

- 2026-11-26: Model operasi diubah dari alat bantu analis menjadi decision engine otonom
  (koreksi dari pemilik project). Parameter yang sebelumnya menunggu Finance/Phase 0 kini
  diturunkan mesin; manusia hanya menetapkan batas governance.
- 2026-11-26: Kriteria STOP_NEGLIGIBLE dikoreksi. Sebelumnya: "CI mencakup 0 dan cukup sempit".
  Cacatnya terlihat di simulasi: CI [−4,6rb; 23,5rb] dinilai "nol", padahal efek 17,6rb (MDE)
  belum tersingkir. Sekarang: batas atas CI harus < hurdle + MEI.
- 2026-11-27: Guardrail stockout diubah dari level absolut menjadi kenaikan dibanding baseline. Pada data
  nyata (Fruit, 14 hari terakhir) porsi hari stockout store-SKU yang dijual sudah bermedian 15,6% dan 50 dari
  51 toko melewati 5% sebelum ada eksperimen, sehingga batas absolut akan memblokir hampir semua toko tanpa
  kaitan dengan offer. Sekarang: hanya pasangan store-SKU yang pernah memiliki stok dihitung, dan toko
  diblokir dari offer baru bila porsi hari stockout SKU uji naik lebih dari `max_stockout_increase_test_skus`
  (default 0,05) dibanding 28 hari sebelum eksperimen.
- 2026-11-27: Guardrail opt-out dan complaint mensyaratkan bukti statistik. Pada simulasi, event opt-out yang
  tersebar merata 5% sudah memicu suspend karena dengan 114 penerima selisih tingkat melewati 1 poin hanya
  karena kebetulan. Sekarang suspend bila selisih melewati batas governance dan batas bawah satu sisi 95%
  selisihnya di atas nol.
- 2026-11-27: Global holdout dibuat benar-benar global. Sebelumnya undian holdout memakai salt per eksperimen,
  sehingga member bisa menjadi holdout untuk satu kategori tetapi menerima offer kategori lain, dan holdout
  tidak dikeluarkan dari eksperimen. Sekarang satu undian per member (`global_holdout_share`) berlaku untuk
  semua rollout produksi dan eksperimen. Pada data nyata 27 Nov 2026, rencana tetap Fruit 5% dan tidak ada
  member holdout di antara 15.045 account eksperimen. Evaluasi produksi vs holdout berjalan setiap 28 hari;
  kebijakan dengan CI 95% kontribusi bersih total di bawah nol dihentikan otomatis.
- 2026-11-27: Fairness monitor memisahkan coverage dan fairness sesuai kesepakatan. Fairness diukur sebagai
  akses ke offer di antara member yang eligible per region, format toko, masa menjadi member, dan kuartil belanja;
  kelompok ditandai bila aksesnya di bawah 80% akses keseluruhan, minimal 100 member, dan signifikan (CI 95%).
  Peringatan diteruskan ke pemilik governance; mesin tidak mengubah targeting di tengah eksperimen. Pada data nyata
  (Fruit, 15.045 eligible) rasio akses semua kelompok 0,96-1,04. Coverage yang timpang dicatat terpisah: kuartil
  belanja terendah 19,7% eligible vs tertinggi 81,2%, dan member < 1 tahun 40,7% vs 1-3 tahun 73,9%, karena
  aturan minimal trip dan recency. `dim_store.store_type` berisi nilai "LOMBOK" untuk 5 toko (nama region).
- 2026-11-27: Registry kebijakan, model card, dan drift (MLO). Setiap kebijakan yang diluncurkan tercatat dengan
  versi kode (commit git dan sidik jari paket), hash konfigurasi dan governance, snapshot data, desain uji, profil
  fitur, approval otomatis dalam batas governance, dan rencana rollback; model card ditulis saat peluncuran dan
  diperbarui saat keputusan. Drift diukur dengan PSI pada setiap rollout produksi terhadap profil saat kebijakan
  diuji (waspada >= 0,1, alert >= 0,25). Pada data nyata, PSI populasi Fruit antara 30 Okt dan 27 Nov 2026 adalah
  0,000-0,003 untuk semua fitur, jauh di bawah batas waspada. Alert drift memberi peringatan; penghentian
  kebijakan tetap diputuskan oleh evaluasi global holdout yang mengukur dampak sebenarnya.
- 2026-11-27: Exposure dan funnel (EXL) memakai data yang sudah ada sebelum menunggu App. Terkirim dibaca dari
  `RXL_LOYALTY_SYNC_VOUCHER_LOG` di DBWH dengan `voucher_id` sebagai `VOUCHER_CODE`; ditukar dibaca dari
  `core.fact_sales.promo_id` untuk promo POS khusus eksperimen yang dicatat di `config/activation.json`; dilihat
  menunggu event App di `ml_stg.hp_offer_exposure`. Pada data nyata, 92,8% dari 2.500 voucher terbaru berhasil
  tersinkron (dihitung per voucher; per baris log tampak 47% gagal karena percobaan ulang). Tingkat gagal di atas
  batas governance memicu daftar sinkron ulang untuk App team; penukaran oleh kelompok pembanding dicatat sebagai
  kontaminasi. Analisis tetap ITT.
- 2026-11-28: Data terlambat ditangani mesin tanpa aksi. Sebuah hari dianggap lengkap bila jumlah barisnya minimal
  50% dari median 28 hari sebelumnya, sehingga hari yang baru terisi sebagian tidak dihitung. Bila data lengkap
  terakhir lebih dari 2 hari sebelum kemarin, mesin tidak meluncurkan, tidak meluncurkan cohort 2, dan tidak
  me-rollout kebijakan produksi; guardrail dan funnel tetap dipantau karena sumbernya terpisah. Evaluasi eksperimen
  menunggu sampai seluruh jendela outcome tercakup data lengkap, dan evaluasi holdout dihitung sampai hari data
  lengkap terakhir agar kedua kelompok dibandingkan pada jendela yang sama. Alert dan paket tindakan untuk DBA dibuat
  sekali per kejadian; mesin melanjutkan otomatis saat data masuk. Pada data nyata per 28 Nov 2026, `fact_sales`
  lengkap sampai 26 Nov (terlambat 1 hari). Uji penerimaan Tahap 1 (`tests/test_tahap1_skenario.py`) mencakup
  data terlambat, efek negatif, serta stockout, pengiriman gagal, dan opt-out yang terjadi bersamaan.
- 2026-11-28: Guardrail berlaku juga untuk rollout produksi (GRD). Setiap hari mesin memantau setiap kebijakan
  produksi pada periode rollout yang sedang berjalan: stockout SKU uji per toko dibanding baseline 28 hari, dan
  opt-out serta complaint penerima dibanding global holdout. Toko yang melewati batas diblokir dari rollout
  berikutnya, tetapi membernya tetap dihitung di evaluasi holdout (ITT). Opt-out atau complaint yang terbukti
  lebih tinggi menghentikan kebijakan produksi secara otomatis; penghentian, termasuk karena holdout negatif,
  dicatat di registry dan model card. Uji selisih proporsi kini memakai SE gabungan di bawah H0: dengan SE terpisah,
  kelompok pembanding kecil tanpa kejadian memberi variansi nol sehingga selisih acak tampak signifikan. Ini
  relevan karena global holdout produksi hanya 10% dari populasi kategori.
- 2026-11-28: Nilai kumulatif lintas kebijakan (HLD untuk EXE). Setiap kali global holdout dievaluasi, mesin juga
  menghitung nilai tambah seluruh portofolio: gabungan member semua kebijakan produksi, termasuk yang sudah
  dihentikan, dibandingkan dengan global holdout sejak kebijakan pertama masuk produksi. Karena holdout adalah satu
  undian global per member, member yang ada di beberapa kebijakan dihitung sekali. Nilai tambah total adalah efek
  per member dikali jumlah member produksi; business case memakai batas bawah CI 95%. Kebijakan yang dihentikan
  tetap dihitung karena efek jangka panjangnya, termasuk perilaku menunggu diskon, tidak hilang saat offer berhenti.
- 2026-11-29: Backtest Buy It Again (BIA) vs rekomendasi populer. Delapan titik potong dua mingguan; setiap titik
  memakai riwayat 180 hari sebelumnya dan menilai pembelian 14 hari setelahnya. Half-life recency dipilih mesin dari
  empat titik pertama (tuning) dan diuji pada empat titik berikutnya, sehingga hasil uji tidak ikut memilih
  parameter. CI 95% memakai SE yang dikelompokkan per member karena member yang sama muncul di beberapa titik. Pada
  data nyata per 29 Nov 2026 (16.887 member di periode uji Okt-Nov), hit rate@10 personal 80,7% vs populer 54,3%,
  selisih 26,4 poin (CI 25,8-27,0); recall@10 22,9% vs 7,3%. Half-life terbaik 180 hari (hit rate tuning 7 hari
  75,7%, 30 hari 78,7%, 180 hari 80,0%, 365 hari 80,0%): pembelian ulang grocery lebih ditentukan frekuensi jangka
  panjang daripada pembelian terakhir. Metrik ini mengukur ketepatan prediksi, bukan dampak incremental.
- 2026-11-29: Mesin memakai hasil backtest BIA sendiri. Saat menyiapkan paket App, mesin menjalankan backtest bila
  hasil terakhir berumur 28 hari atau lebih, mencatat `BIA_TUNED`, dan membuat daftar Buy It Again dengan half-life
  terpilih. Bila riwayat kurang, mesin memakai half-life sebelumnya (awal 30 hari). Daftar ini sama untuk semua
  kelompok eksperimen sehingga perubahan half-life tidak mencemari pengukuran promosi.
- 2026-11-30: Fairness diperluas dari akses ke dampak (FAI). Setiap evaluasi eksperimen menghitung dampak bersih offer
  per kelompok (region, format toko, masa member, kuartil belanja) pada member target: treatment vs kontrol di dalam
  kelompok yang sama, CUPED, dikurangi biaya. Atribut kelompok diambil per tanggal peluncuran agar tidak terpengaruh
  hasil. Perbedaan antarkelompok diuji dengan uji heterogenitas (Cochran Q); kelompok minimal `min_group_size` member
  dengan CI dampak sepenuhnya di bawah nol ditandai "dirugikan" dan dilaporkan, tidak mengubah keputusan eksperimen.
  Nilai diskon yang benar-benar ditukar per kelompok menunggu data redeem POS.
- 2026-11-30: Contact policy (CPL). Mesin mencatat setiap payload offer (eksperimen dan produksi) di ledger kontak dan
  menerapkan tiga aturan sebelum randomisasi atau rollout: (1) satu aksi utama, yaitu anggota eksperimen aktif di
  kedua kelompok tidak disentuh rollout produksi, sedangkan penerima offer yang masih berlaku dan penerima rollout
  terakhir kebijakan produksi tidak masuk eksperimen baru; (2) frequency cap, maksimal 2 offer per member per 28 hari
  (governance `contact_policy`); (3) slot eksperimen eksklusif berbasis HMAC, satu slot selama mesin menjalankan satu
  eksperimen. Karena pengecualian dilakukan sebelum randomisasi, estimasi eksperimen tetap tidak bias; harganya adalah
  populasi eksperimen yang lebih kecil selama kebijakan produksi berjalan. Ledger diperiksa setiap siklus; pelanggaran
  batas dicatat sebagai `CONTACT_CAP_BREACH`.
- 2026-11-30: ID eksperimen memakai slug kategori (huruf besar, karakter selain huruf dan angka menjadi `-`), misalnya
  `PEPITO-PROMO-01-C02-011-DAIRY-PRODUCT`, karena nama departemen di data nyata mengandung spasi dan ID dipakai
  sebagai kunci `promo_id` POS. Nama folder run juga disanitasi. Kategori asli tetap dipakai untuk membaca data.
- 2026-11-30: Perintah `hp replay` menjalankan mesin hari demi hari pada data historis; setiap langkah hanya melihat
  transaksi sebelum tanggalnya. Opsi `--inject-effect` menambahkan efek simulasi ke outcome eksperimen agar jalur
  produksi dapat diuji; evaluasi global holdout tetap memakai transaksi asli. Status member, consent, dan stok toko
  memakai potret tanggal akhir, sehingga replay menguji mekanisme, bukan merekonstruksi histori secara persis.
- 2026-11-30: Guardrail stockout diperketat agar tidak bereaksi pada fluktuasi alami. Replay data nyata dengan efek
  simulasi menunjukkan aturan lama memblokir sekitar 41 toko FRUIT dalam sebulan tanpa promo nyata, karena blokir
  menumpuk permanen dan hanya membandingkan kenaikan dengan batas. Aturan baru: toko diblokir bila kenaikan porsi
  stockout melewati `max_stockout_increase_test_skus` dan batas bawah satu sisi 95%-nya di atas nol, dengan SE dari
  variasi porsi stockout harian toko itu selama baseline 28 hari. Daftar blokir dihitung ulang setiap hari; toko yang
  pulih dilepas (`GUARDRAIL_STORE_RELEASE`, `PRODUCTION_STORE_RELEASE`). Untuk produksi, blokir pada hari rollout
  berasal dari jendela rollout sebelumnya. Blokir baru dapat terjadi setelah minimal 3 hari data dalam jendela.
  Replay ulang: penerima produksi 2.903, 2.063, 2.396, 723 (sebelumnya 2.903, 1.256, 1.099, 169); toko terblokir di
  akhir periode 2 (sebelumnya 41). Sisa keterbatasan: guardrail per toko belum membedakan guncangan pasokan yang
  serentak di banyak toko dari dampak promo, karena belum ada pembanding.
- 2026-11-30: Guardrail stockout membandingkan setiap toko dengan median kenaikan toko lain. Offer memakai semua SKU
  kategori, sehingga tidak ada SKU pembanding di kategori yang sama. Pengukuran di data nyata (lima jendela rollout
  FRUIT tanpa promo nyata): pembanding kategori lain di toko yang sama tidak menurunkan blokir palsu (6 Okt: 15 toko
  menjadi 13-19), sedangkan pengurangan median seluruh toko menurunkannya menjadi 2. Karena median juga menyerap
  promo yang menaikkan stockout merata, median kenaikan seluruh toko diuji terpisah: bila melewati batas secara
  signifikan, mesin mencatat `GUARDRAIL_STOCKOUT_SYSTEMIC` dan melaporkannya tanpa memblokir toko secara massal.
- 2026-11-30: Ringkasan eksekutif (EXE) memuat ekonomi pelanggan produksi vs global holdout: selisih penjualan
  bersih, diskon yang diterima, dan kontribusi bersih per member (ITT, CUPED) beserta totalnya; retensi sebagai porsi
  member yang berbelanja dalam 28 hari terakhir; kontribusi per Rp1 diskon tambahan bila diskon tambahan signifikan;
  dan eksposur voucher maksimum eksperimen dan produksi. Diskon diambil dari `discount_total` transaksi POS sehingga
  dapat diukur sebelum `promo_id` tercatat; nilai voucher yang ditukar dan CLV menyusul.
- 2026-11-30: Operasi harian (OPS) memakai satu perintah `hp daily` dengan urutan sinkron member, refresh tabel mesin,
  dan langkah mesin. Run aman diulang: kunci file mencegah run ganda, langkah mesin dilewati bila tanggal yang sama
  sudah dijalankan, dan kegagalan sumber data menghentikan langkah berikutnya tanpa aksi. Alert keluar lewat webhook
  chat dan/atau SMTP internal yang dikonfigurasi lewat env var (tanpa layanan berbayar), selalu juga ke outbox lokal.
  Yang dikirim sebagai alert hanya kegagalan langkah dan peristiwa berat; keputusan rutin masuk ringkasan harian.
  Pendaftaran Task Scheduler dilakukan DBA dengan `scripts/register_daily_task.ps1`.
- 2026-11-30: Aktivasi aplikasi diterima sebagai consent pemasaran (dikonfirmasi pemilik proyek). Run harian
  produksi memakai `--assume-app-consent`: member aktif aplikasi tanpa catatan consent dianggap setuju, member yang
  tercatat menolak (`marketing_consent = false`) tetap dikecualikan. Data opt-out dari aplikasi dipetakan ke
  `dim_member.marketing_consent = false` begitu tersedia. Saat run pertama tanpa flag ini, consent kosong untuk
  seluruh 26.069 member aplikasi sehingga mesin memutuskan NO_GO.
- 2026-11-30: Run harian berhenti bila sumber tidak terbaca. `core.fact_sales` dan tabel `core` lain memakai RLS,
  dan role `hp_engine` tanpa policy membaca 0 baris tanpa error; run pertama mengosongkan `hp_member_profile` dan
  mesin hanya menahan diri. Script grant DBA kini membuat policy `rls_hp_engine`; sebelum refresh, `hp daily`
  memastikan sumber terbaca dan membatalkan refresh bila kosong; langkah mesin gagal dengan alert bila member atau
  transaksi yang dimuat kosong.
- 2026-11-30: Status mesin produksi dicadangkan di PostgreSQL (`ml_stg.hp_engine_file`). Status eksperimen hanya
  ada di folder `outputs/engine` server mesin, sehingga kehilangan folder merusak eksperimen yang berjalan dan UI
  di mesin lain tidak dapat menampilkan pilot. Setiap run harian menyalin file yang berubah; `hp state-restore`
  memulihkan dan menolak menimpa status lokal yang lebih baru. File `RESTRICTED` (ID member asli) hanya terbaca
  oleh `hp_engine`; UI membaca sisanya lewat RLS dan tidak pernah menampilkan PII.
- 2026-12-01: Kampanye nyata ditunda karena aplikasi membership dikelola pihak ketiga yang belum dapat mengirim
  voucher personal. Manajemen membutuhkan bukti sebelum menyetujui mesin, sehingga pembuktian dilakukan lewat
  simulasi. Respons member direkayasa di atas transaksi nyata: member yang membeli di data nyata dianggap tetap
  membeli (voucher menjadi subsidi), member lain dapat terdorong membeli dengan peluang dari kalibrasi promo historis
  (log-odds pembelian kategori per toko-minggu terhadap kedalaman diskon) dan frekuensi belanjanya sendiri. Seluruh
  evaluasi, holdout, dan ekonomi mesin berjalan tanpa diubah di atas transaksi rekaan itu. Run harian berjalan
  dengan `--simulate` di folder status terpisah (`outputs/simulation`) agar kunci kontak dan riwayat eksperimen
  nyata tidak tercemar; semua alert diberi label `[SIMULASI]`. Klaim yang dibawa ke manajemen adalah keputusan mesin
  lebih baik daripada cara promosi lain di bawah asumsi perilaku yang sama, bukan besar efek promosi yang sebenarnya.
- 2026-12-02: Bukti simulasi ditampilkan di UI (tab **Bukti simulasi** pada mesin promosi) agar manajemen tidak perlu
  membaca file laporan. `sim-proof` mencadangkan `proof_result.json` dan laporannya ke PostgreSQL (cadangan `proof`),
  dan run harian simulasi menulis catatan harian berisi angka gabungan (`simulation_daily.jsonl`) di folder status.
  UI dengan `--state-from-pg` menarik cadangan `simulation` dan `proof`; file berlabel RESTRICTED tetap tidak terbaca
  oleh pengguna UI karena policy RLS.
- 2026-12-02: Mesin win-back (WBK) dibangun di atas mesin keputusan yang sama dengan PRM (program `winback`). Sasaran:
  member dengan kunjungan terakhir 30–180 hari lalu yang sudah melewati jarak kunjungan khasnya, diprioritaskan
  menurut nilai kontribusi 12 bulan. Penawaran: voucher belanja semua kategori dengan diskon terkecil yang menjaga
  margin dan batas potongan `winback.max_discount_rp`. Estimand, desain, dan aturan keputusan sama dengan PRM. Contact
  policy kini lintas mesin: setiap mesin membaca buku kontak dan eksperimen aktif mesin lain, sehingga satu member
  hanya berada di satu aksi. WBK berjalan sebagai langkah `winback` di run harian, termasuk mode simulasi.
- 2026-12-02: `sim-proof` juga membuktikan WBK di titik mulai yang sama dengan PRM, dengan strategi pembanding pada
  populasi member yang mulai menjauh. Respons WBK memakai kemiringan gabungan kalibrasi promo; ini dicatat di laporan
  sebagai asumsi terbesar bagian WBK.
- 2026-12-02: Hasil `sim-proof` pertama di data nyata (Fruit, diskon 5%, 5 titik mulai, 200 pengulangan): alarm
  palsu 2,1% dan daya deteksi pada MDE 79%; voucher merugi Rp250–390 per member target di semua skenario dan mesin
  berhenti 100%. Kalibrasi promo massal hanya menaikkan peluang beli sekitar 1% pada diskon 5%, sehingga tidak ada
  skenario yang menguntungkan. Ditambahkan skenario `batas_atas` (semua member yang melihat voucher dan tidak akan
  membeli dianggap membeli) untuk membandingkan efek maksimum voucher dengan MDE. Bila batas atas di bawah MDE, mesin
  selalu berhenti; ini mencegah kerugian tetapi juga melewatkan keuntungan kecil yang tidak dapat dibuktikan, dan
  dilaporkan apa adanya.
- 2026-12-02: Perubahan gate detektabilitas (metodologi terkunci, dicatat di sini). Efek realistis kini dibatasi
  **batas atas efek voucher** yang dihitung dari data untuk setiap kandidat: rata-rata per member target dari
  (1 − peluang member itu membeli dalam masa voucher) × (kontribusi satu kunjungan khas member − diskon). Ini efek
  bila setiap member yang tadinya tidak akan membeli ternyata membeli sekali. Alasan: hasil sim-proof pertama di data
  nyata menunjukkan mesin meluncurkan voucher Fruit 5% yang batas atasnya jauh di bawah MDE, karena asumsi lama
  (kontribusi kategori bisa naik 100%) tidak memperhitungkan bahwa voucher sekali pakai paling banyak menambah satu
  kunjungan. Diskon lebih besar tidak menaikkan batas atas; yang dapat menaikkannya adalah mekanisme yang menghasilkan
  lebih dari satu kunjungan tambahan atau populasi yang lebih besar. Gate dapat dimatikan lewat governance
  `upper_bound_gate`. `sim-proof` tetap menguji kandidat tanpa gate dan melaporkan putusan gate per titik mulai.
- 2026-12-03: Arbitrase PRM vs WBK. Sebelumnya member yang bisa disasar kedua mesin jatuh ke mesin yang meluncur
  lebih dulu, sehingga populasi eksperimen bergantung pada urutan langkah harian. Kini irisan populasi (kunjungan
  terakhir 30–60 hari) dibagi sebelum randomisasi dengan aturan yang tidak memakai data hasil: member yang sudah
  melewati jarak kunjungan khasnya minimal 1,5× ke WBK, sisanya ke PRM. Arbitrase berbasis nilai harapan ditunda
  sampai ada estimasi uplift per mesin dari eksperimen; sebelum itu "nilai harapan" hanya asumsi. Aturan aktif hanya
  saat kedua mesin berjalan bersama (governance `arbitration`).
- 2026-12-03: Mesin pelengkap (CMP) dibangun sebagai program ketiga. Kandidat adalah pasangan kategori dari lift
  co-occurrence keranjang; target adalah pembeli rutin kategori jangkar dengan porsi belanja pelengkap kecil. Karena
  target belum membeli pelengkap, efek realistis CMP memakai batas atas voucher (dikali
  `complement.assumed_max_conversion`), bukan asumsi kenaikan kontribusi kategori. Alokasi slot eksperimen kini
  melihat slot yang dipakai mesin lain, sehingga mesin paralel tidak memilih slot yang sama. Run harian menjalankan
  semua program tambahan yang terdaftar di `hp/interfaces/cli/programs.py`.
- 2026-12-03: Mesin discovery (DSC) dibangun sebagai program keempat. Skor member untuk kategori tujuan = porsi
  belanjanya di setiap kategori × kemiripan kosinus kategori itu dengan kategori tujuan; target adalah member yang
  belum membeli kategori tujuan dalam 12 bulan. Efek realistis memakai batas atas voucher seperti CMP.
- 2026-12-03: Mesin bundle (BND) dibangun sebagai program kelima: diskon kategori kedua bila dibeli bersama
  kategori jangkar dalam satu transaksi, untuk member yang membeli keduanya tetapi jarang bersamaan. Batas atas
  bundle tidak memasukkan kunjungan baru karena bundle menambah isi keranjang, bukan kunjungan.
- 2026-12-03: NBA versi pertama: member aktif dialokasikan acak berbobot ke satu mesin aksi (PRM, CMP, DSC, BND)
  per periode 91 hari, berbasis HMAC, dengan propensitas dicatat per eksperimen. Pemilihan berbasis nilai harapan
  ditunda sampai ada estimasi uplift dari eksperimen nyata. Dengan NBA semua mesin aksi berjalan paralel tanpa
  slot; konsekuensinya setiap mesin menguji di populasi yang lebih kecil, yang akan disetel di tahap fine-tuning.
- 2026-12-03: TCH (waktu dan kanal) dibangun sebagai lapisan di atas payload semua mesin aksi: separuh penerima
  dikirimi pada jadwal personal (sehari sebelum perkiraan kunjungan, jam favorit), separuh pada jadwal tetap, lalu
  dibandingkan dari tingkat penukaran. Uji ini di dalam kelompok penerima sehingga estimand utama tidak berubah.
- 2026-12-03: JRN versi transaksi: urutan kategori beranda per member (porsi belanja terbaru + discovery) dan
  backtest NDCG@5 terhadap urutan populer. Uji A/B di App menunggu event sesi.
- 2026-12-03: Kepemilikan RPL, LOY, STR, SRV, SUP, SBS, dan PUR dipindahkan dari Adi ke Tristan atas persetujuan
  Adi. RPL dibangun sebagai program keenam: pengingat beli ulang tanpa diskon untuk pembeli rutin yang mendekati
  jadwal belinya; batas atas tanpa pengurang diskon. RPL masuk alokasi NBA (bobot PRM 0,3, RPL 0,25, CMP, DSC,
  BND masing-masing 0,15). Kanal non-push dari TCH kini mempertahankan kanal asli mesin (notifikasi untuk RPL).
- 2026-12-03: LOY (poin pengganti diskon, biaya = poin × porsi yang ditukar) dan SUP (promo didanai supplier,
  biaya dan margin memakai porsi PEPITO, gate relevansi sama dengan offer internal) dibangun sebagai program
  ketujuh dan kedelapan; keduanya masuk alokasi NBA. SUP NO_GO sampai data pendanaan supplier tersedia.
- 2026-12-03: SBS (pasangan SKU pengganti dan backtest), STR (file voucher aktif dan pesan struk untuk POS), SRV
  (kartu konteks staf data minimum dan klasifikasi feedback dengan LLM lokal Ollama, cadangan aturan), dan PUR
  (forecast kategori × toko × minggu dengan pemilihan metode lewat backtest WAPE) dibangun tanpa dependensi baru.
  LLM berjalan di server internal; ID dan data pribadi member tidak dikirim ke LLM.
- 2026-12-03: AST dibangun dengan LLM lokal di server internal (Ollama: qwen3:14b dan bge-m3), sesuai prinsip
  tanpa layanan berbayar. LLM hanya memahami dan merangkai; produk, harga, dan penawaran berasal dari data
  internal, dan ada cadangan tanpa LLM. Nama produk menunggu nama kolom di core.dim_item (product_name_column).
- 2026-12-03: Kepemilikan SEG, AFF, TIM, CLV, PRP, MIN, dan STO dipindahkan dari Adi ke Tristan atas persetujuan
  Adi; C36, RDY, PRV, dan OPS tetap milik Adi. Ketujuhnya dibangun dengan backtest terhadap pembanding sederhana
  (docs/23). PRP mengalahkan skor targeting dalam memprediksi pembelian, tetapi tidak menggantikan targeting karena
  peluang beli tinggi berarti subsidi; PRP diuji sebagai pembatas lewat eksperimen. Output CLI dibuat tahan
  terhadap konsol Windows yang tidak mendukung semua karakter.
- 2026-12-03: Status modul di katalog kini otomatis: "Sudah dibangun" bila semua item pengembangan selesai. Item
  yang menunggu pihak luar (data, integrasi, hasil eksperimen nyata) dipindah ke daftar "Menunggu pihak luar" dan
  tidak menghalangi status tersebut. Semua 37 item pengembangan yang tersisa diselesaikan (docs/24).
- 2026-12-03: Model lanjutan hanya dipakai bila menang di backtest yang sama: BG/NBD + Gamma-Gamma untuk CLV,
  Kaplan-Meier untuk TIM, gradient boosting dan efek libur untuk PUR. PRP dikalibrasi (Platt) dan tersedia sebagai
  pembatas targeting lewat governance `propensity_exclusion`, default mati sampai dibuktikan eksperimen.
- 2026-12-03: Pembelajaran kebijakan (`hp learn-policy`) dibangun dari outcome eksperimen yang kini disimpan saat
  evaluasi: tabel efek segmen × mesin, T-learner dengan Qini, IPS, Thompson sampling, dan optimasi diskon per segmen
  dalam plafon. Hasilnya baru dipakai mesin bila governance `nba.mode` diubah ke `value` atau `adaptive`; default
  `weighted` agar perilaku mesin tidak berubah sebelum ada eksperimen nyata yang selesai.
- 2026-12-03: Lengan tambahan diacak di antara penerima tanpa mengubah estimasi utama: WBK pesan tanpa voucher (30%),
  LOY poin vs voucher diskon (50:50). Holdout Buy It Again 10% untuk mengukur nilai rekomendasi. Batas push per
  periode di TCH; member di atas batas dikirim in-app.
- 2026-12-03: Halaman UI generik untuk mesin aksi (CMP dan DSC secara default) dan bagian CMP/DSC di sim-proof.
  Dunia simulasi memodelkan respons per jenis program (pengingat, poin, bundle, jadwal personal) dengan parameter
  per skenario. scipy dan scikit-learn ditambahkan sebagai dependensi.
- 2026-12-03: Integrasi dengan App dan POS belum mungkin dilakukan, sehingga pengembangan berlanjut di Dunia
  Simulasi di atas data nyata (docs/25). Mesin berjalan di jalur kode produksi; App, POS, dan respons member
  direkayasa. Efek sebenarnya per voucher dicatat di file kebenaran yang tidak pernah dibaca mesin (dijaga tes),
  sehingga UI dapat membandingkan efek yang diukur mesin dengan efek sebenarnya. Dunia simulasi kini memodelkan
  kelelahan kontak lintas mesin, opt-out dan komplain (dikirim ke guardrail dan mengeluarkan member dari audiens
  berikutnya), waktu penawaran dilihat, biaya poin, biaya kanal, dan dana supplier.
- 2026-12-03: Replay historis Juni–Desember tidak menggambarkan mesin dengan populasi sekarang: member eligible
  pertengahan tahun hanya sekitar 2.800 (vs 16.800 akhir November), sehingga semua mesin NO_GO dengan benar.
  Diputuskan memakai **dunia proyeksi**: data nyata sampai hari terakhir, lalu belanja member diputar ke depan
  (`hp sim-world-replay --project-until`). Member lama (belanja pertama lebih dari 364 hari lalu) mengulang minggu
  yang sama tahun lalu; member baru mengulang salah satu minggu belanjanya dalam 13 minggu terakhir (dipilih acak
  tetap per member dan minggu). Asumsi tambahan ini ditampilkan di UI; harga mengikuti periode sumber.
- 2026-12-03: Dunia simulasi memperlihatkan bahwa pembagian NBA berbobot tetap membuat semua mesin terlalu kecil
  untuk membuktikan dampak bila delapan mesin aktif bersamaan (PRM hanya kebagian sekitar 2.900 dari 16.800 member
  eligible). NBA kini memakai **antrean sesuai daya uji** (`nba.mode = queue`, default): mesin pertama yang lolos
  uji kelayakan hanya mengambil porsi member secukupnya agar rasio dampak/MDE tetap di atas batas dengan margin
  `queue_margin` (1,2); member lain tetap tersedia untuk mesin berikutnya menurut urutan `nba.queue`. Kohort
  eksperimen yang berjalan dikunci oleh kebijakan kontak, sehingga kelompok kontrol tidak tercemar. Kandidat tetap
  diperingkat dengan rasio pada populasi penuh. Mode `weighted`, `value`, dan `adaptive` tetap tersedia.
