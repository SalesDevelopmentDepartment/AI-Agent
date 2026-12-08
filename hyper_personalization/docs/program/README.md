# Program Hyper-Personalization PEPITO

> Dokumen ini dihasilkan dari katalog modul (`hp/interfaces/web/engines/catalog/`) dan `config/team.json`. Jangan diubah langsung: ubah katalog, lalu jalankan `uv run hp docs`.

Dokumen ini adalah ruang lingkup yang disepakati: semua modul yang akan dibangun, urutan pembangunannya, kriteria selesai setiap tahap, dan pembagian kerja tim. Sumbernya adalah dokumen strategi `Hyper_Personalization_Retail_Strategy_ML_AI_PEPITO_Internal_Development.docx` dan kesepakatan diskusi yang tercatat di [decision log](../00_decision_log.md).

Total 46 modul dalam 6 lapisan.

## Prinsip yang disepakati

1. **Mesin memutuskan, tim mengeksekusi**. Manajemen hanya menetapkan batas governance satu kali. Parameter keputusan (kategori, diskon, target, ukuran sampel) diturunkan mesin dari data, bukan diminta ke Finance atau tim lain.
2. **Bukti sebelum skala**. Setiap mesin aksi wajib membuktikan dampaknya lewat eksperimen acak sebelum masuk produksi. Ukuran keberhasilan adalah tambahan kontribusi bersih per member target, bukan klik atau penukaran voucher.
3. **Metodologi terkunci**. Randomisasi berstrata dengan HMAC, ITT, CUPED, dua tahap O'Brien-Fleming, gatekeeping, dan aturan keputusan ditetapkan sebelum hasil terlihat.
4. **Shadow dulu**. Mesin berjalan di data nyata tanpa eksekusi sampai kriteria Tahap 2 terpenuhi. Pilot live baru dimulai setelah Tahap 1 dan 2 selesai.
5. **Kompleksitas hanya bila terbukti**. Model kompleks (uplift, propensity, bandit, MILP, LLM) ditunda sampai pemicunya terpenuhi dan terbukti mengalahkan baseline yang lebih sederhana.
6. **Pembanding jangka panjang**. Global holdout 10% tidak pernah menerima offer personal, untuk mengukur nilai kumulatif dan perilaku menunggu diskon.
7. **Aman dan dapat diaudit**. Kredensial hanya lewat environment variable, SQL Server hanya dibaca, UI hanya menampilkan agregat tanpa PII, setiap keputusan dan perubahan governance tercatat.

## Lapisan dan modul

| Lapisan | Modul | Rincian |
|---|---|---|
| 1. Fondasi Data & Intelligence | C36, RDY, SEG, AFF, PPI, SOW, LCO, MOM, TIM, CLV, PRP, UPL | [1_data.md](1_data.md) |
| 2. Mesin Aksi | PRM, BIA, RPL, WBK, CMP, DSC, LOY, SBS, BND, SUP, AVR, TCH | [2_action.md](2_action.md) |
| 3. Orkestrasi Keputusan | CPL, NBA, BDT, OPT | [3_orchestration.md](3_orchestration.md) |
| 4. Pengalaman Pelanggan | APP, JRN, STR, SRV, AST | [4_experience.md](4_experience.md) |
| 5. Insight Fungsi Bisnis | MIN, STO, PUR, EXE | [5_insight.md](5_insight.md) |
| 6. Pembelajaran & Assurance | EXP, GOV, HLD, EXL, GRD, FAI, PRV, MLO, OPS | [6_assurance.md](6_assurance.md) |

## Status saat ini

| Status | Jumlah |
|---|---|
| Aktif · shadow | 1 |
| Sudah dibangun | 45 |
| Sebagian dibangun | 0 |
| Direncanakan | 0 |
| Ditunda sampai ada pemicu | 0 |

## Roadmap

Tahap berikutnya dimulai saat kriteria selesai tahap sebelumnya terpenuhi, bukan berdasarkan jadwal.

### Tahap 1 · Keandalan mesin (Sebagian)

Fokus: Exposure, guardrail, global holdout, fairness, keandalan operasi, registry policy.

**Selesai jika:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

| Modul | Status | Penanggung jawab |
|---|---|---|
| RDY Data Readiness Gate | Sudah dibangun | Adi |
| EXP Mesin Eksperimen | Sudah dibangun | Tristan Ramdhani |
| GOV Governance & Audit Trail | Sudah dibangun | Tristan Ramdhani |
| HLD Global Holdout | Sudah dibangun | Tristan Ramdhani |
| EXL Exposure & Funnel | Sudah dibangun | Tristan Ramdhani |
| GRD Guardrail | Sudah dibangun | Tristan Ramdhani |
| FAI Fairness Monitor | Sudah dibangun | Tristan Ramdhani |
| PRV Privasi & Consent | Sudah dibangun | Adi |
| MLO Registry, Drift & Model Card | Sudah dibangun | Tristan Ramdhani |
| OPS Keandalan Operasi | Sudah dibangun | Adi |

### Tahap 2 · Data nyata & shadow (Berjalan)

Fokus: Ekstrak harian, gate data nyata, backtest baseline, shadow mode, integrasi App.

**Selesai jika:** Gate lolos, baseline mengalahkan pembandingnya, shadow berjalan beberapa minggu tanpa error atau pelanggaran governance, integrasi App teruji.

| Modul | Status | Penanggung jawab |
|---|---|---|
| C36 Customer 360 & Identitas | Sudah dibangun | Adi |
| SEG Segmentasi Pelanggan | Sudah dibangun | Tristan Ramdhani |
| TIM Interval & Waktu Pembelian | Sudah dibangun | Tristan Ramdhani |
| APP Aktivasi In-App | Sudah dibangun | Tristan Ramdhani |

### Tahap 3 · Pilot live voucher (Berikutnya)

Fokus: Siklus plan, cohort 1, interim, cohort 2, keputusan. Buy It Again live di semua kelompok.

**Selesai jika:** Satu siklus selesai dengan keputusan yang valid secara statistik, apa pun hasilnya, dengan exposure tercatat dan tanpa kontaminasi.

| Modul | Status | Penanggung jawab |
|---|---|---|
| PRM Personalized Promotion | Aktif · shadow | Tristan Ramdhani |
| BIA Buy It Again | Sudah dibangun | Tristan Ramdhani |

### Tahap 4 · Multi-aksi (Belum dimulai)

Fokus: Action catalog, pengingat, win-back, pelengkap, discovery, poin loyalty, contact policy, eksperimen paralel.

**Selesai jika:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

| Modul | Status | Penanggung jawab |
|---|---|---|
| AFF Afinitas & Asosiasi Produk | Sudah dibangun | Tristan Ramdhani |
| PPI Preferensi Personal | Sudah dibangun | Tristan Ramdhani |
| SOW Celah Belanja | Sudah dibangun | Tristan Ramdhani |
| LCO Tahap Pelanggan | Sudah dibangun | Tristan Ramdhani |
| CLV Risiko Tidak Aktif & CLV | Sudah dibangun | Tristan Ramdhani |
| RPL Replenishment Reminder | Sudah dibangun | Tristan Ramdhani |
| WBK Win-back | Sudah dibangun | Tristan Ramdhani |
| CMP Produk Baru (Pelengkap + Penemuan) | Sudah dibangun | Tristan Ramdhani |
| DSC Product Discovery | Sudah dibangun | Tristan Ramdhani |
| LOY Benefit Non-Harga (Poin Loyalty) | Sudah dibangun | Tristan Ramdhani |
| CPL Contact Policy & Slot Eksperimen | Sudah dibangun | Tristan Ramdhani |
| MIN Merchandising Insight | Sudah dibangun | Tristan Ramdhani |
| STO Insight Toko untuk Store Ops | Sudah dibangun | Tristan Ramdhani |

### Tahap 5 · Next Best Action (Belum dimulai)

Fokus: Tabel efek segmen × aksi, eksplorasi terkendali, off-policy evaluation, uplift bila mengalahkan tabel segmen.

**Selesai jika:** Dalam eksperimen, kebijakan NBA mengalahkan kebijakan satu-aksi terbaik dari Tahap 4.

| Modul | Status | Penanggung jawab |
|---|---|---|
| MOM Misi Belanja | Sudah dibangun | Tristan Ramdhani |
| UPL Efek per Pelanggan (Uplift) | Sudah dibangun | Tristan Ramdhani |
| NBA Next Best Action | Sudah dibangun | Tristan Ramdhani |
| EXE Customer Economics untuk Manajemen | Sudah dibangun | Tristan Ramdhani |

### Tahap 6 · Perluasan (Belum dimulai)

Fokus: Bundle, waktu & kanal, promo supplier, journey, toko, model kompleks. LLM paling akhir.

**Selesai jika:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

| Modul | Status | Penanggung jawab |
|---|---|---|
| PRP Purchase Propensity | Sudah dibangun | Tristan Ramdhani |
| SBS Rekomendasi Substitusi | Sudah dibangun | Tristan Ramdhani |
| BND Bundle Personal | Sudah dibangun | Tristan Ramdhani |
| SUP Promo Dibiayai Supplier | Sudah dibangun | Tristan Ramdhani |
| AVR Pemulihan Stok | Sudah dibangun | Tristan Ramdhani |
| TCH Optimasi Waktu & Kanal | Sudah dibangun | Tristan Ramdhani |
| BDT Eksplorasi Adaptif (Contextual Bandit) | Sudah dibangun | Tristan Ramdhani |
| OPT Optimasi Offer (MILP) | Sudah dibangun | Tristan Ramdhani |
| JRN Shopping Journey Personal | Sudah dibangun | Tristan Ramdhani |
| STR Personalisasi di Toko & POS | Sudah dibangun | Tristan Ramdhani |
| SRV Customer-Aware Service | Sudah dibangun | Tristan Ramdhani |
| AST Asisten Belanja (LLM) | Sudah dibangun | Tristan Ramdhani |
| PUR Sinyal Permintaan untuk Purchasing | Sudah dibangun | Tristan Ramdhani |

## Pembagian kerja

### Tristan Ramdhani · 42 modul

Inti keputusan: eksperimen, assurance, mesin aksi utama, orkestrasi, kanal App

| Tahap | Modul | Status | Pekerjaan berikutnya |
|---|---|---|---|
| 1 | EXL Exposure & Funnel | Sudah dibangun | Menunggu: Event viewed dari App |
| 1 | EXP Mesin Eksperimen | Sudah dibangun | Pemeliharaan |
| 1 | FAI Fairness Monitor | Sudah dibangun | Menunggu: Redeem POS per kelompok (promo_id) |
| 1 | GOV Governance & Audit Trail | Sudah dibangun | Pemeliharaan |
| 1 | GRD Guardrail | Sudah dibangun | Menunggu: Event opt-out dan complaint dari App |
| 1 | HLD Global Holdout | Sudah dibangun | Pemeliharaan |
| 1 | MLO Registry, Drift & Model Card | Sudah dibangun | Pemeliharaan |
| 2 | APP Aktivasi In-App | Sudah dibangun | Menunggu: Integrasi App oleh vendor (spesifikasi docs/12) |
| 2 | SEG Segmentasi Pelanggan | Sudah dibangun | Pemeliharaan |
| 2 | TIM Interval & Waktu Pembelian | Sudah dibangun | Pemeliharaan |
| 3 | BIA Buy It Again | Sudah dibangun | Menunggu: Integrasi App oleh vendor (spesifikasi docs/12) |
| 3 | PRM Personalized Promotion | Aktif · shadow | Menunggu: Integrasi App oleh vendor (spesifikasi docs/12) |
| 4 | AFF Afinitas & Asosiasi Produk | Sudah dibangun | Menunggu: Nama produk dari core.dim_item (product_name_column) |
| 4 | CLV Risiko Tidak Aktif & CLV | Sudah dibangun | Pemeliharaan |
| 4 | CMP Produk Baru (Pelengkap + Penemuan) | Sudah dibangun | Menunggu: Integrasi App oleh vendor (spesifikasi docs/12) |
| 4 | CPL Contact Policy & Slot Eksperimen | Sudah dibangun | Menunggu: Event opt-out dari App |
| 4 | DSC Product Discovery | Sudah dibangun | Menunggu: Integrasi App oleh vendor (spesifikasi docs/12) |
| 4 | LCO Tahap Pelanggan | Sudah dibangun | Pemeliharaan |
| 4 | LOY Benefit Non-Harga (Poin Loyalty) | Sudah dibangun | Menunggu: Sistem poin di App dan pencatatan poin per member |
| 4 | MIN Merchandising Insight | Sudah dibangun | Pemeliharaan |
| 4 | PPI Preferensi Personal | Sudah dibangun | Menunggu: Data berat/isi SKU yang lengkap (saat ini sekitar 38% SKU) |
| 4 | RPL Replenishment Reminder | Sudah dibangun | Menunggu: Integrasi App oleh vendor (spesifikasi docs/12) |
| 4 | SOW Celah Belanja | Sudah dibangun | Pemeliharaan |
| 4 | STO Insight Toko untuk Store Ops | Sudah dibangun | Menunggu: Data stok harian andal untuk menggabungkan peluang lokal dengan ketersediaan |
| 4 | WBK Win-back | Sudah dibangun | Menunggu: Integrasi App oleh vendor (spesifikasi docs/12) |
| 5 | EXE Customer Economics untuk Manajemen | Sudah dibangun | Menunggu: promo_id POS untuk diskon yang benar-benar ditukar |
| 5 | MOM Misi Belanja | Sudah dibangun | Pemeliharaan |
| 5 | NBA Next Best Action | Sudah dibangun | Menunggu: Hasil eksperimen nyata setelah pilot live |
| 5 | UPL Efek per Pelanggan (Uplift) | Sudah dibangun | Menunggu: Hasil eksperimen nyata setelah pilot live |
| 6 | AST Asisten Belanja (LLM) | Sudah dibangun | Menunggu: Nama produk dari core.dim_item (product_name_column) |
| 6 | AVR Pemulihan Stok | Sudah dibangun | Menunggu: Pemberitahuan saat stok kembali dan arahan ke toko lain butuh kanal pesan ke member |
| 6 | BDT Eksplorasi Adaptif (Contextual Bandit) | Sudah dibangun | Menunggu: Hasil eksperimen nyata setelah pilot live |
| 6 | BND Bundle Personal | Sudah dibangun | Menunggu: Integrasi App oleh vendor (spesifikasi docs/12) |
| 6 | JRN Shopping Journey Personal | Sudah dibangun | Menunggu: Event sesi App (view, search, add-to-cart) |
| 6 | OPT Optimasi Offer (MILP) | Sudah dibangun | Menunggu: Hasil eksperimen nyata setelah pilot live |
| 6 | PRP Purchase Propensity | Sudah dibangun | Menunggu: Hasil eksperimen nyata setelah pilot live |
| 6 | PUR Sinyal Permintaan untuk Purchasing | Sudah dibangun | Menunggu: Pembanding forecast yang dipakai Purchasing saat ini |
| 6 | SBS Rekomendasi Substitusi | Sudah dibangun | Menunggu: Data stok store-SKU harian yang andal |
| 6 | SRV Customer-Aware Service | Sudah dibangun | Menunggu: Kanal layanan dan aturan akses data minimum |
| 6 | STR Personalisasi di Toko & POS | Sudah dibangun | Menunggu: Integrasi POS untuk menampilkan dan mencatat penawaran di kasir |
| 6 | SUP Promo Dibiayai Supplier | Sudah dibangun | Menunggu: Data pendanaan supplier per promo per SKU (saat ini belum tercatat di sistem; input lewat config) |
| 6 | TCH Optimasi Waktu & Kanal | Sudah dibangun | Menunggu: Event exposure per jam dan kanal dari App |

### Adi · 4 modul

Fondasi data, model skor, insight bisnis, privasi, operasi harian

| Tahap | Modul | Status | Pekerjaan berikutnya |
|---|---|---|---|
| 1 | OPS Keandalan Operasi | Sudah dibangun | Menunggu: Pendaftaran jadwal dan tabel cadangan di server mesin oleh DBA |
| 1 | PRV Privasi & Consent | Sudah dibangun | Menunggu: Consent per tujuan dan opt-out dari sumber resmi App |
| 1 | RDY Data Readiness Gate | Sudah dibangun | Pemeliharaan |
| 2 | C36 Customer 360 & Identitas | Sudah dibangun | Pemeliharaan |

Pekerjaan dikerjakan berurutan per tahap. Modul di tahap yang belum dimulai tidak dikerjakan sebelum kriteria tahap sebelumnya terpenuhi, kecuali persiapan data yang menjadi dependensinya.

## Cara mengerjakan

Alur branch, commit, dan pull request: [06_alur_kerja_tim.md](../06_alur_kerja_tim.md). Persiapan developer: [07_onboarding_developer.md](../07_onboarding_developer.md). Setiap pull request yang menyelesaikan pekerjaan memindahkan butir dari `pending` ke `built` di katalog, lalu menjalankan `uv run hp docs` agar dokumen ini ikut diperbarui.
