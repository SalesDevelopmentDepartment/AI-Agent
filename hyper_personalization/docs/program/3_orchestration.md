# 3. Orkestrasi Keputusan

> Dokumen ini dihasilkan dari katalog modul (`hp/interfaces/web/engines/catalog/`) dan `config/team.json`. Jangan diubah langsung: ubah katalog, lalu jalankan `uv run hp docs`.

Memilih satu tindakan terbaik per pelanggan dari semua mesin aksi, termasuk pilihan untuk tidak melakukan apa pun.

Rujukan dokumen strategi: Dokumen §8. Jumlah modul: 4.

[Kembali ke ringkasan program](README.md)

### CPL · Contact Policy & Slot Eksperimen

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/cpl-contact` |
| Ukuran keberhasilan | Opt-out & kontaminasi antareksperimen |
| Kanal atau pemakai | Semua kanal |
| Bergantung pada | C36 Customer 360 & Identitas |
| Dipakai oleh | RPL Replenishment Reminder, WBK Win-back, CMP Produk Baru (Pelengkap + Penemuan), DSC Product Discovery, LOY Benefit Non-Harga (Poin Loyalty), TCH Optimasi Waktu & Kanal, NBA Next Best Action, STR Personalisasi di Toko & POS |

**Pertanyaan bisnis:** Berapa banyak pesan yang boleh diterima pelanggan, dan bagaimana beberapa eksperimen berjalan tanpa saling mencemari?

Satu aksi utama per pelanggan per periode, frequency cap, dan slot eksperimen yang saling eksklusif.

**Alur kerja**

1. **Slot**: Pelanggan dibagi ke slot eksklusif.
2. **Cap**: Batas frekuensi per periode.
3. **Prioritas**: Arbitrase sederhana.

**Data yang dibutuhkan**

- Kandidat aksi dari semua mesin
- Riwayat kontak
- Consent

**Keluaran**

- Alokasi slot eksperimen
- Daftar kontak yang diizinkan

**Sudah dibangun**

- Ledger kontak dari setiap payload offer eksperimen dan produksi
- Satu aksi utama: anggota eksperimen aktif (kedua kelompok) tidak disentuh rollout produksi; penerima offer yang masih berlaku dan penerima rollout terakhir kebijakan produksi tidak masuk eksperimen baru
- Frequency cap per member per periode (governance contact_policy), diterapkan sebelum randomisasi sehingga eksperimen tetap tidak bias
- Slot eksperimen eksklusif berbasis HMAC, dialokasikan per eksperimen
- Pemantauan kontak per siklus di tab Pemantauan dan halaman modul
- Buku kontak dan kunci eksperimen lintas mesin: PRM dan WBK saling membaca sebelum memilih member
- Arbitrase PRM vs WBK sebelum randomisasi: member di irisan (kunjungan terakhir 30-60 hari) yang sudah melewati jarak kunjungan khasnya minimal 1,5x ke WBK, sisanya ke PRM (governance arbitration)
- Arbitrase lintas mesin berbasis nilai per segmen dari tabel efek (bobot alokasi per segmen)
- Analisis opt-out menurut frekuensi kontak lintas mesin (hp executive)

**Menunggu pihak luar**

- Event opt-out dari App

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Dokumen §8.3 frequency cap
- Kesepakatan: contact policy dan eksperimen paralel, Tahap 4

### NBA · Next Best Action

| | |
|---|---|
| Tahap | 5 · Next Best Action |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/nba-nba` |
| Ukuran keberhasilan | Nilai kebijakan vs aksi tunggal terbaik |
| Kanal atau pemakai | Semua kanal |
| Bergantung pada | CPL Contact Policy & Slot Eksperimen, PRM Personalized Promotion, RPL Replenishment Reminder, WBK Win-back, CMP Produk Baru (Pelengkap + Penemuan), DSC Product Discovery, LOY Benefit Non-Harga (Poin Loyalty) |
| Dipakai oleh | LCO Tahap Pelanggan, BDT Eksplorasi Adaptif (Contextual Bandit), OPT Optimasi Offer (MILP) |

**Pertanyaan bisnis:** Dari semua aksi yang tersedia, tindakan mana yang terbaik untuk setiap member hari ini?

Orkestrator yang memilih satu aksi utama per member berdasarkan bukti dari mesin-mesin lain, termasuk pilihan tanpa aksi.

**Alur kerja**

1. **Kandidat aksi**: Aksi dari semua mesin, termasuk tanpa aksi.
2. **Arbitrase**: Satu aksi per member per periode.
3. **Eksplorasi**: Sebagian keputusan diacak dengan probabilitas tercatat.
4. **Evaluasi**: Off-policy & holdout.

**Data yang dibutuhkan**

- Efek per segmen dari setiap mesin
- Contact policy & frequency cap

**Keluaran**

- Satu aksi utama per member
- Eksplorasi terkendali untuk pembelajaran

**Sudah dibangun**

- Alokasi satu mesin aksi per member aktif per periode (91 hari) secara acak berbobot (governance nba), berbasis HMAC sehingga stabil dan dapat diaudit
- Propensitas alokasi dicatat per eksperimen (nba_allocation.json) untuk evaluasi off-policy
- Member yang mulai menjauh tetap diatur arbitrase WBK; semua mesin aksi berjalan paralel tanpa slot
- Pemilihan berbasis nilai per segmen dari tabel efek (governance nba.mode = value), tetap dengan eksplorasi dan propensitas tercatat per member
- Evaluasi off-policy (IPS) kebijakan berbasis nilai vs kebijakan saat ini dari propensitas tercatat
- Antrean sesuai daya uji (governance nba.mode = queue, default): mesin mengambil member secukupnya agar ujinya dapat dibuktikan dengan margin, sisanya untuk mesin berikutnya sesuai urutan nba.queue
- NBO v2: tiap siklus mesin menyusun kebijakan per segmen (RFM atau tahap pelanggan) dari tabel efek eksperimen selesai semua mesin; aksi dengan nilai bersih tertinggi, atau tanpa aksi bila semua <= 0
- NBO tidur sampai >= nbo.min_programs mesin punya bukti per segmen dan batas bawah selisih nilai per member vs alokasi sekarang > 0; saat aktif menggantikan antrean, nbo.explore_share tetap diacak

**Menunggu pihak luar**

- Hasil eksperimen nyata setelah pilot live

**Kriteria selesai Tahap 5:** Dalam eksperimen, kebijakan NBA mengalahkan kebijakan satu-aksi terbaik dari Tahap 4.

**Dasar kesepakatan**

- Dokumen §8.1–8.4
- Kesepakatan: Tahap 5, tabel efek segmen × aksi dari eksperimen

### BDT · Eksplorasi Adaptif (Contextual Bandit)

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/bdt-bandit` |
| Ukuran keberhasilan | Regret vs kebijakan tetap |
| Kanal atau pemakai | Semua kanal |
| Bergantung pada | NBA Next Best Action, GRD Guardrail |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Bisakah mesin menggeser porsi aksi ke yang lebih baik sambil tetap belajar?

Thompson Sampling atau LinUCB untuk menyeimbangkan eksplorasi dan eksploitasi setelah NBA terbukti.

**Alur kerja**

1. **Prior**: Dari hasil eksperimen.
2. **Alokasi**: Porsi aksi diperbarui berkala.
3. **Pengaman**: Guardrail dan batas eksplorasi.

**Data yang dibutuhkan**

- Log keputusan dengan probabilitas
- Feedback outcome yang andal

**Keluaran**

- Kebijakan alokasi adaptif

**Sudah dibangun**

- Thompson sampling untuk bobot alokasi NBA dengan porsi minimum dan langkah perubahan dibatasi (governance nba.mode = adaptive)

**Menunggu pihak luar**

- Hasil eksperimen nyata setelah pilot live

**Pemicu untuk mulai:** NBA mengalahkan aksi tunggal, variasi aksi layak, feedback andal, dan guardrail berjalan.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §5.3, §11.3
- Kesepakatan: bandit ditunda sampai baseline eksperimen dan guardrail matang

### OPT · Optimasi Offer (MILP)

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/opt-offer-opt` |
| Ukuran keberhasilan | Nilai teralokasi vs heuristik |
| Kanal atau pemakai | Semua kanal |
| Bergantung pada | NBA Next Best Action, UPL Efek per Pelanggan (Uplift) |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Kombinasi pelanggan, SKU, diskon, dan budget mana yang memaksimalkan nilai dalam semua batas?

Optimasi berkendala untuk alokasi offer di bawah batas margin, stok, budget, dan frequency cap.

**Alur kerja**

1. **Objective**: Nilai bersih yang diharapkan.
2. **Batas**: Margin, stok, budget, cap.
3. **Solusi**: MILP dibanding heuristik.

**Data yang dibutuhkan**

- Estimasi efek per aksi
- Batas governance
- Stok & budget

**Keluaran**

- Alokasi offer optimal per siklus

**Sudah dibangun**

- Optimasi diskon per segmen dalam plafon anggaran (knapsack pilihan ganda, dibanding heuristik)

**Menunggu pihak luar**

- Hasil eksperimen nyata setelah pilot live

**Pemicu untuk mulai:** Estimasi efek per aksi cukup andal dan heuristik terbukti meninggalkan nilai.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §5.3 offer optimization
- Kesepakatan: MILP ditunda
