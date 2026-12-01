# 6. Pembelajaran & Assurance

> Dokumen ini dihasilkan dari katalog modul (`hp/interfaces/web/engines/catalog/`) dan `config/team.json`. Jangan diubah langsung: ubah katalog, lalu jalankan `uv run hp docs`.

Menjamin keputusan mesin benar, aman, adil, dan dapat diaudit.

Rujukan dokumen strategi: Dokumen §9–10. Jumlah modul: 9.

[Kembali ke ringkasan program](README.md)

### EXP · Mesin Eksperimen

| | |
|---|---|
| Tahap | 1 · Keandalan mesin |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/exp-experiment` |
| Ukuran keberhasilan | Validitas keputusan statistik |
| Kanal atau pemakai | Mesin internal |
| Bergantung pada | tidak ada |
| Dipakai oleh | UPL Efek per Pelanggan (Uplift), PRM Personalized Promotion, RPL Replenishment Reminder, WBK Win-back, CMP Complementary Recommendation, DSC Product Discovery, LOY Benefit Non-Harga (Poin Loyalty), SBS Rekomendasi Substitusi, BND Bundle Personal, SUP Promo Dibiayai Supplier, HLD Global Holdout, GRD Guardrail |

**Pertanyaan bisnis:** Apakah sebuah tindakan benar-benar menambah keuntungan, dan seberapa yakin kita?

Kerangka eksperimen yang dipakai semua mesin aksi: acak berstrata, ITT, CUPED, dua tahap O'Brien-Fleming, gatekeeping, dan aturan keputusan yang ditetapkan sebelum hasil terlihat.

**Alur kerja**

1. **Rancang**: MDE, power, alokasi.
2. **Acak**: Berstrata, HMAC.
3. **Estimasi**: CUPED per strata.
4. **Putuskan**: Aturan terkunci.

**Data yang dibutuhkan**

- Assignment berstrata
- Outcome per account
- Kovariat pra-perlakuan

**Keluaran**

- Estimasi efek dan interval
- Keputusan scale, redesign, atau stop

**Sudah dibangun**

- Randomisasi berstrata dan HMAC
- CUPED per strata
- O'Brien-Fleming 2 tahap dan gatekeeping
- Aturan keputusan termasuk batas efek minimum
- Replay hari demi hari pada data historis tanpa eksekusi, dengan opsi efek simulasi (uv run hp replay)

**Kriteria selesai Tahap 1:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

**Dasar kesepakatan**

- Dokumen §9.3
- Kesepakatan: metodologi eksperimen terkunci setelah diskusi

### GOV · Governance & Audit Trail

| | |
|---|---|
| Tahap | 1 · Keandalan mesin |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/gov-governance` |
| Ukuran keberhasilan | Pelanggaran governance (target nol) |
| Kanal atau pemakai | Platform ini |
| Bergantung pada | tidak ada |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Dalam batas apa mesin boleh bertindak, siapa yang mengubahnya, dan mengapa mesin memutuskan sesuatu?

Batas governance ditetapkan sekali oleh manajemen. Setiap perubahan dan setiap keputusan mesin tercatat.

**Alur kerja**

1. **Tetapkan**: Batas satu kali.
2. **Jalankan**: Mesin di dalam batas.
3. **Catat**: Setiap keputusan dan alasannya.

**Data yang dibutuhkan**

- config/governance.json
- Log keputusan per siklus

**Keluaran**

- Riwayat perubahan batas
- engine_state dan laporan per siklus

**Sudah dibangun**

- Batas governance dengan default
- Fine-tuning dan riwayat perubahan di UI
- Decision log dan engine_state

**Kriteria selesai Tahap 1:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

**Dasar kesepakatan**

- Dokumen §10.3
- Kesepakatan: mesin memutuskan, manusia hanya menetapkan batas

### HLD · Global Holdout

| | |
|---|---|
| Tahap | 1 · Keandalan mesin |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/hld-holdout` |
| Ukuran keberhasilan | Nilai produksi vs holdout |
| Kanal atau pemakai | Mesin internal |
| Bergantung pada | EXP Mesin Eksperimen |
| Dipakai oleh | EXE Customer Economics untuk Manajemen |

**Pertanyaan bisnis:** Dalam jangka panjang, apakah personalisasi menambah nilai atau hanya melatih pelanggan menunggu diskon?

Sekelompok pelanggan yang tidak pernah menerima offer personal, sebagai pembanding jangka panjang.

**Alur kerja**

1. **Sisihkan**: 10% dari populasi produksi.
2. **Ikuti**: Outcome berkala.
3. **Bandingkan**: Produksi vs holdout.

**Data yang dibutuhkan**

- Assignment holdout
- Outcome jangka panjang

**Keluaran**

- Efek kumulatif dan perilaku menunggu diskon

**Sudah dibangun**

- Satu undian global per member untuk semua kebijakan, dicatat setiap rollout
- Holdout dikeluarkan dari eksperimen sehingga tidak pernah menerima offer personal
- Evaluasi otomatis setiap 28 hari: kontribusi total, kontribusi kategori, dan pembelian harga penuh
- Indikator menunggu diskon dan penghentian otomatis kebijakan produksi yang terbukti negatif
- Hasil evaluasi holdout di tab Pemantauan dan halaman modul
- Ringkasan lintas kebijakan untuk Customer Economics (EXE): nilai kumulatif semua kebijakan produksi, termasuk yang dihentikan, setiap kali holdout dievaluasi

**Kriteria selesai Tahap 1:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

**Dasar kesepakatan**

- Kesepakatan: holdout jangka panjang sesuai temuan studi Alibaba

### EXL · Exposure & Funnel

| | |
|---|---|
| Tahap | 1 · Keandalan mesin |
| Status | Sebagian dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/exl-exposure` |
| Ukuran keberhasilan | Delivery, view, redemption rate |
| Kanal atau pemakai | Mesin internal |
| Bergantung pada | APP Aktivasi In-App |
| Dipakai oleh | TCH Optimasi Waktu & Kanal |

**Pertanyaan bisnis:** Dari penerima yang dipilih mesin, berapa yang benar-benar menerima, melihat, dan menukarkan offer?

Mesin membaca exposure dan menandai eksperimen yang tidak dapat ditafsirkan jika delivery rendah.

**Alur kerja**

1. **Baca**: Exposure harian.
2. **Funnel**: Per kelompok eksperimen.
3. **Tandai**: Bila delivery di bawah batas.

**Data yang dibutuhkan**

- Log sinkronisasi voucher loyalty (DBWH)
- Penukaran promo POS per member
- Event viewed dari App

**Keluaran**

- Funnel assigned → delivered → viewed → redeemed
- Peringatan delivery rendah

**Sudah dibangun**

- Struktur exposure dan instruksi pencatatan
- Funnel harian ditetapkan, terkirim, dilihat, ditukar per cohort
- Terkirim dari log sinkronisasi loyalty DBWH; voucher gagal dikirim ulang lewat App team bila tingkat gagal melewati batas
- Ditukar dari fact_sales dengan promo_id eksperimen di config/activation.json
- Deteksi kontaminasi kelompok pembanding dan funnel di laporan evaluasi
- Langkah tanpa sumber data dilaporkan tidak terpantau
- Funnel di tab Pemantauan dan halaman modul

**Yang harus dikerjakan**

- [ ] Event viewed dari App ke ml_stg.hp_offer_exposure (bersama APP)
- [ ] Promo POS khusus eksperimen dan pencatatan promo_id oleh POS/IT saat pilot

**Kriteria selesai Tahap 1:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

**Dasar kesepakatan**

- Dokumen §3 tahap 7, §4.1 campaign & contact
- Kesepakatan: Tahap 1, exposure wajib untuk mengukur uplift

### GRD · Guardrail

| | |
|---|---|
| Tahap | 1 · Keandalan mesin |
| Status | Sebagian dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/grd-guardrail` |
| Ukuran keberhasilan | Pelanggaran guardrail |
| Kanal atau pemakai | Mesin internal |
| Bergantung pada | EXP Mesin Eksperimen |
| Dipakai oleh | BDT Eksplorasi Adaptif (Contextual Bandit) |

**Pertanyaan bisnis:** Apakah eksperimen merugikan pelanggan atau operasi, dan kapan harus dihentikan?

Stockout, opt-out, complaint, dan biaya dipantau harian dengan penghentian otomatis.

**Alur kerja**

1. **Pantau**: Metrik harian.
2. **Bandingkan**: Batas governance.
3. **Suspend**: Hentikan sementara bila dilanggar.

**Data yang dibutuhkan**

- Stok store-SKU
- Opt-out & complaint
- Biaya diskon

**Keluaran**

- Status guardrail harian
- Suspend otomatis

**Sudah dibangun**

- Aturan SUSPEND_GUARDRAIL
- Pemantauan harian selama eksperimen di siklus mesin
- Status guardrail di tab Pemantauan dan halaman modul
- Stockout SKU uji dari stok harian nyata: kenaikan vs baseline 28 hari di atas median toko lain yang melewati batas dan variasi harian toko itu (satu sisi 95%), blokir offer baru per toko yang dinilai ulang setiap hari
- Stockout sistemik (median seluruh toko melewati batas) dilaporkan tanpa blokir massal
- Opt-out dan complaint: selisih penerima vs pembanding dengan uji satu sisi 95% (SE gabungan), suspend otomatis
- Guardrail tanpa sumber data dilaporkan tidak terpantau, bukan dianggap aman
- Guardrail rollout produksi: stockout memblokir toko dari rollout berikutnya dan dilepas saat stok pulih; opt-out dan complaint penerima vs global holdout menghentikan kebijakan produksi otomatis
- Penghentian produksi tercatat di registry dan model card
- Guardrail frekuensi kontak dari CPL: ledger kontak diperiksa setiap siklus, pelanggaran batas dicatat sebagai CONTACT_CAP_BREACH

**Yang harus dikerjakan**

- [ ] Sumber event opt-out dan complaint dari App (bersama EXL dan APP)

**Kriteria selesai Tahap 1:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

**Dasar kesepakatan**

- Dokumen §11.1 guardrails
- Kesepakatan: Tahap 1

### FAI · Fairness Monitor

| | |
|---|---|
| Tahap | 1 · Keandalan mesin |
| Status | Sebagian dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/fai-fairness` |
| Ukuran keberhasilan | Kesenjangan manfaat antarwilayah |
| Kanal atau pemakai | Mesin internal |
| Bergantung pada | PRM Personalized Promotion |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Apakah manfaat personalisasi terbagi secara wajar dan tidak menjadi diskriminasi harga?

Distribusi manfaat per wilayah dan toko, kedalaman diskon, dan frekuensi menerima offer, dipisahkan dari isu akurasi.

**Alur kerja**

1. **Agregasi**: Manfaat per wilayah dan toko.
2. **Bandingkan**: Terhadap populasi eligible.
3. **Laporkan**: Ketimpangan yang melewati batas.

**Data yang dibutuhkan**

- Penerima offer per wilayah dan toko
- Kedalaman diskon

**Keluaran**

- Laporan fairness per siklus
- Peringatan ketimpangan

**Sudah dibangun**

- Laporan fairness setiap peluncuran eksperimen dan rollout produksi
- Kelompok: region, format toko, masa menjadi member, kuartil belanja 12 bulan
- Coverage dilaporkan terpisah dari fairness
- Peringatan ketimpangan dengan aturan 80% dan uji signifikansi, untuk ditinjau pemilik governance
- Pemeriksaan kedalaman diskon seragam; harga dasar tidak dipersonalisasi
- Tabel fairness dan coverage di tab Pemantauan dan halaman modul
- Dampak bersih offer per kelompok di setiap evaluasi eksperimen, dengan uji heterogenitas dan penandaan kelompok yang dirugikan

**Yang harus dikerjakan**

- [ ] Nilai diskon yang ditukar per kelompok (butuh redeem POS dari EXL)

**Kriteria selesai Tahap 1:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

**Dasar kesepakatan**

- Dokumen §10.1 risiko dan kontrol
- Kesepakatan: fairness monitoring, dua konsep dipisahkan

### PRV · Privasi & Consent

| | |
|---|---|
| Tahap | 1 · Keandalan mesin |
| Status | Sebagian dibangun |
| Penanggung jawab | Adi |
| Branch | `modul/prv-privacy` |
| Ukuran keberhasilan | Insiden privasi (target nol) |
| Kanal atau pemakai | Semua lapisan |
| Bergantung pada | C36 Customer 360 & Identitas |
| Dipakai oleh | SRV Customer-Aware Service, AST Asisten Belanja (LLM) |

**Pertanyaan bisnis:** Apakah setiap penggunaan data pelanggan sah, minimum, dan menghormati pilihannya?

Pseudonimisasi, data minimum, consent per tujuan, dan hak pelanggan sesuai UU PDP.

**Alur kerja**

1. **Minimalkan**: Hanya data yang perlu.
2. **Saring**: Consent per tujuan.
3. **Lindungi**: Pseudonim dan akses terbatas.

**Data yang dibutuhkan**

- Status consent per tujuan
- Kebijakan akses data

**Keluaran**

- Data terpseudonimisasi
- Filter consent pada setiap keputusan

**Sudah dibangun**

- Pseudonimisasi HMAC
- Filter consent di targeting
- UI hanya menampilkan agregat
- Aktivasi aplikasi diterima sebagai consent penawaran; member yang tercatat menolak tetap dikecualikan

**Yang harus dikerjakan**

- [ ] Consent per tujuan dan opt-out dari sumber resmi App ke dim_member.marketing_consent

**Kriteria selesai Tahap 1:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

**Dasar kesepakatan**

- Dokumen §10.2 pelindungan data pribadi
- Kesepakatan: PII tidak pernah tampil di UI

### MLO · Registry, Drift & Model Card

| | |
|---|---|
| Tahap | 1 · Keandalan mesin |
| Status | Sebagian dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/mlo-mlops` |
| Ukuran keberhasilan | Drift terdeteksi sebelum berdampak |
| Kanal atau pemakai | Mesin internal |
| Bergantung pada | tidak ada |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Versi policy atau model mana yang sedang berjalan, apakah datanya bergeser, dan apa batasannya?

Registry versi policy, model card otomatis, dan pemantauan drift fitur serta skor.

**Alur kerja**

1. **Versi**: Hash konfigurasi policy.
2. **Kartu**: Tujuan, data, batasan.
3. **Drift**: Distribusi dibandingkan antarsiklus.

**Data yang dibutuhkan**

- Versi policy dan model
- Distribusi fitur per siklus

**Keluaran**

- Model card per versi
- Peringatan drift

**Sudah dibangun**

- Versi policy berbasis hash konfigurasi
- Registry kebijakan: versi kode, hash konfigurasi dan governance, snapshot data, desain, approval, rollback
- Model card otomatis saat peluncuran dan diperbarui saat keputusan
- Drift fitur dan skor dengan PSI pada setiap rollout produksi, peringatan waspada dan alert
- Registry, model card, dan drift di tab Pemantauan dan halaman modul

**Yang harus dikerjakan**

- [ ] Retraining policy dan champion/challenger saat model terlatih mulai dipakai (Tahap 5)

**Kriteria selesai Tahap 1:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

**Dasar kesepakatan**

- Dokumen §10.3 model governance dan MLOps
- Kesepakatan: Tahap 1

### OPS · Keandalan Operasi

| | |
|---|---|
| Tahap | 1 · Keandalan mesin |
| Status | Sebagian dibangun |
| Penanggung jawab | Adi |
| Branch | `modul/ops-operations` |
| Ukuran keberhasilan | Siklus sukses tanpa intervensi |
| Kanal atau pemakai | Mesin internal |
| Bergantung pada | RDY Data Readiness Gate |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Apakah mesin berjalan setiap hari dengan aman, dan apa yang terjadi saat sesuatu gagal?

Penjadwalan harian, aman dijalankan ulang, fallback ke tanpa aksi saat data gagal, log, dan alert.

**Alur kerja**

1. **Jadwal**: Sync, profil, mesin.
2. **Jaga**: Idempotent dan fallback.
3. **Alert**: Kegagalan dan keterlambatan.

**Data yang dibutuhkan**

- Jadwal harian
- Status sumber data

**Keluaran**

- Run log
- Alert ke tim data

**Sudah dibangun**

- Shadow mode harian dan state mesin
- Sinkronisasi member terskrip
- Fallback tanpa aksi: data transaksi terlambat atau hari terakhir tidak lengkap menahan peluncuran, evaluasi, dan rollout; mesin melanjutkan otomatis saat data lengkap
- Evaluasi menunggu sampai jendela outcome tercakup data lengkap; holdout dievaluasi sampai hari data lengkap terakhir
- Alert data terlambat sekali per kejadian dengan paket tindakan untuk DBA
- Status kesegaran data di tab Pemantauan dan halaman modul
- Run harian uv run hp daily: sinkron member, refresh tabel mesin, langkah mesin; kunci agar tidak berjalan ganda, mesin tidak dijalankan dua kali untuk tanggal yang sama, berhenti tanpa aksi saat sumber data gagal
- Alert ke kanal tim lewat webhook chat dan email SMTP internal (env var), selalu juga ke outbox; ringkasan harian keputusan mesin
- Skrip Task Scheduler scripts/register_daily_task.ps1 dan riwayat run harian di halaman modul
- Run berhenti dengan alert bila sumber terbaca kosong (misalnya policy RLS hilang): refresh dibatalkan sebelum tabel mesin dikosongkan, langkah mesin gagal bila member atau transaksi kosong
- Panduan aktivasi DBA di docs/09_aktivasi_run_harian.md
- Cadangan status mesin dan riwayat run ke PostgreSQL setiap run (hanya file yang berubah), hp state-restore untuk memulihkan, dan UI yang menampilkan pilot produksi dari cadangan tanpa file RESTRICTED

**Yang harus dikerjakan**

- [ ] Pendaftaran jadwal dan tabel cadangan (sql/postgres/04_engine_state_backup.sql) di server mesin oleh DBA
- [ ] URL webhook chat atau server SMTP internal dari tim IT

**Kriteria selesai Tahap 1:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

**Dasar kesepakatan**

- Kesepakatan: Tahap 1 keandalan operasi
