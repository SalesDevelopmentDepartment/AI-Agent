# Program Hyper-Personalization PEPITO

> Dokumen ini dihasilkan dari katalog modul (`hp/interfaces/web/engines/catalog/`) dan `config/team.json`. Jangan diubah langsung: ubah katalog, lalu jalankan `uv run hp docs`.

Dokumen ini adalah ruang lingkup yang disepakati: semua modul yang akan dibangun, urutan pembangunannya, kriteria selesai setiap tahap, dan pembagian kerja tim. Sumbernya adalah dokumen strategi `Hyper_Personalization_Retail_Strategy_ML_AI_PEPITO_Internal_Development.docx` dan kesepakatan diskusi yang tercatat di [decision log](../00_decision_log.md).

Total 41 modul dalam 6 lapisan.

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
| 1. Fondasi Data & Intelligence | C36, RDY, SEG, AFF, TIM, CLV, PRP, UPL | [1_data.md](1_data.md) |
| 2. Mesin Aksi | PRM, BIA, RPL, WBK, CMP, DSC, LOY, SBS, BND, SUP, TCH | [2_action.md](2_action.md) |
| 3. Orkestrasi Keputusan | CPL, NBA, BDT, OPT | [3_orchestration.md](3_orchestration.md) |
| 4. Pengalaman Pelanggan | APP, JRN, STR, SRV, AST | [4_experience.md](4_experience.md) |
| 5. Insight Fungsi Bisnis | MIN, STO, PUR, EXE | [5_insight.md](5_insight.md) |
| 6. Pembelajaran & Assurance | EXP, GOV, HLD, EXL, GRD, FAI, PRV, MLO, OPS | [6_assurance.md](6_assurance.md) |

## Status saat ini

| Status | Jumlah |
|---|---|
| Aktif · shadow | 1 |
| Sudah dibangun | 4 |
| Sebagian dibangun | 17 |
| Direncanakan | 14 |
| Ditunda sampai ada pemicu | 5 |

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
| EXL Exposure & Funnel | Sebagian dibangun | Tristan Ramdhani |
| GRD Guardrail | Sebagian dibangun | Tristan Ramdhani |
| FAI Fairness Monitor | Sebagian dibangun | Tristan Ramdhani |
| PRV Privasi & Consent | Sebagian dibangun | Adi |
| MLO Registry, Drift & Model Card | Sebagian dibangun | Tristan Ramdhani |
| OPS Keandalan Operasi | Sebagian dibangun | Adi |

### Tahap 2 · Data nyata & shadow (Berjalan)

Fokus: Ekstrak harian, gate data nyata, backtest baseline, shadow mode, integrasi App.

**Selesai jika:** Gate lolos, baseline mengalahkan pembandingnya, shadow berjalan beberapa minggu tanpa error atau pelanggaran governance, integrasi App teruji.

| Modul | Status | Penanggung jawab |
|---|---|---|
| C36 Customer 360 & Identitas | Sebagian dibangun | Adi |
| SEG Segmentasi Pelanggan | Sebagian dibangun | Adi |
| TIM Interval & Waktu Pembelian | Sebagian dibangun | Adi |
| APP Aktivasi In-App | Sebagian dibangun | Tristan Ramdhani |

### Tahap 3 · Pilot live voucher (Berikutnya)

Fokus: Siklus plan, cohort 1, interim, cohort 2, keputusan. Buy It Again live di semua kelompok.

**Selesai jika:** Satu siklus selesai dengan keputusan yang valid secara statistik, apa pun hasilnya, dengan exposure tercatat dan tanpa kontaminasi.

| Modul | Status | Penanggung jawab |
|---|---|---|
| PRM Personalized Promotion | Aktif · shadow | Tristan Ramdhani |
| BIA Buy It Again | Sebagian dibangun | Tristan Ramdhani |

### Tahap 4 · Multi-aksi (Belum dimulai)

Fokus: Action catalog, pengingat, win-back, pelengkap, discovery, poin loyalty, contact policy, eksperimen paralel.

**Selesai jika:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

| Modul | Status | Penanggung jawab |
|---|---|---|
| AFF Afinitas & Asosiasi Produk | Sebagian dibangun | Adi |
| CLV Risiko Tidak Aktif & CLV | Sebagian dibangun | Adi |
| RPL Replenishment Reminder | Direncanakan | Adi |
| WBK Win-back | Sebagian dibangun | Tristan Ramdhani |
| CMP Complementary Recommendation | Direncanakan | Tristan Ramdhani |
| DSC Product Discovery | Direncanakan | Tristan Ramdhani |
| LOY Benefit Non-Harga (Poin Loyalty) | Direncanakan | Adi |
| CPL Contact Policy & Slot Eksperimen | Sebagian dibangun | Tristan Ramdhani |
| MIN Merchandising Insight | Direncanakan | Adi |
| STO Insight Toko untuk Store Ops | Sebagian dibangun | Adi |

### Tahap 5 · Next Best Action (Belum dimulai)

Fokus: Tabel efek segmen × aksi, eksplorasi terkendali, off-policy evaluation, uplift bila mengalahkan tabel segmen.

**Selesai jika:** Dalam eksperimen, kebijakan NBA mengalahkan kebijakan satu-aksi terbaik dari Tahap 4.

| Modul | Status | Penanggung jawab |
|---|---|---|
| UPL Efek per Pelanggan (Uplift) | Ditunda sampai ada pemicu | Tristan Ramdhani |
| NBA Next Best Action | Direncanakan | Tristan Ramdhani |
| EXE Customer Economics untuk Manajemen | Sebagian dibangun | Tristan Ramdhani |

### Tahap 6 · Perluasan (Belum dimulai)

Fokus: Bundle, waktu & kanal, promo supplier, journey, toko, model kompleks. LLM paling akhir.

**Selesai jika:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

| Modul | Status | Penanggung jawab |
|---|---|---|
| PRP Purchase Propensity | Ditunda sampai ada pemicu | Adi |
| SBS Rekomendasi Substitusi | Direncanakan | Adi |
| BND Bundle Personal | Direncanakan | Tristan Ramdhani |
| SUP Promo Dibiayai Supplier | Direncanakan | Adi |
| TCH Optimasi Waktu & Kanal | Direncanakan | Tristan Ramdhani |
| BDT Eksplorasi Adaptif (Contextual Bandit) | Ditunda sampai ada pemicu | Tristan Ramdhani |
| OPT Optimasi Offer (MILP) | Ditunda sampai ada pemicu | Tristan Ramdhani |
| JRN Shopping Journey Personal | Direncanakan | Tristan Ramdhani |
| STR Personalisasi di Toko & POS | Direncanakan | Adi |
| SRV Customer-Aware Service | Direncanakan | Adi |
| AST Asisten Belanja (LLM) | Ditunda sampai ada pemicu | Tristan Ramdhani |
| PUR Sinyal Permintaan untuk Purchasing | Direncanakan | Adi |

## Pembagian kerja

### Tristan Ramdhani · 23 modul

Inti keputusan: eksperimen, assurance, mesin aksi utama, orkestrasi, kanal App

| Tahap | Modul | Status | Pekerjaan berikutnya |
|---|---|---|---|
| 1 | EXL Exposure & Funnel | Sebagian dibangun | Event viewed dari App ke ml_stg.hp_offer_exposure (bersama APP) |
| 1 | EXP Mesin Eksperimen | Sudah dibangun | Pemeliharaan |
| 1 | FAI Fairness Monitor | Sebagian dibangun | Nilai diskon yang ditukar per kelompok (butuh redeem POS dari EXL) |
| 1 | GOV Governance & Audit Trail | Sudah dibangun | Pemeliharaan |
| 1 | GRD Guardrail | Sebagian dibangun | Sumber event opt-out dan complaint dari App (bersama EXL dan APP) |
| 1 | HLD Global Holdout | Sudah dibangun | Pemeliharaan |
| 1 | MLO Registry, Drift & Model Card | Sebagian dibangun | Retraining policy dan champion/challenger saat model terlatih mulai dipakai (Tahap 5) |
| 2 | APP Aktivasi In-App | Sebagian dibangun | Integrasi App dan uji delivery oleh vendor (Tingkat 1) |
| 3 | BIA Buy It Again | Sebagian dibangun | Dievaluasi sebagai keputusan, bukan daftar statis |
| 3 | PRM Personalized Promotion | Aktif · shadow | Integrasi App dan exposure log (aplikasi dikelola pihak ketiga) |
| 4 | CMP Complementary Recommendation | Direncanakan | Belum dimulai: bangun alur Asosiasi → Personalisasi → Eksperimen → Evaluasi |
| 4 | CPL Contact Policy & Slot Eksperimen | Sebagian dibangun | Arbitrase berbasis nilai antar kandidat aksi (saat ini mesin yang lebih dulu mengunci member yang menang); mesin lain (RPL, CMP, dan seterusnya) masuk saat dibangun |
| 4 | DSC Product Discovery | Direncanakan | Belum dimulai: bangun alur Kemiripan → Kandidat → Eksperimen → Evaluasi |
| 4 | WBK Win-back | Sebagian dibangun | Intervensi non-harga (notifikasi tanpa diskon) sebagai pembanding |
| 5 | EXE Customer Economics untuk Manajemen | Sebagian dibangun | Nilai kumulatif lintas mesin lain (RPL, WBK, CMP, dan seterusnya) saat mesin itu masuk produksi |
| 5 | NBA Next Best Action | Direncanakan | Belum dimulai: bangun alur Kandidat aksi → Arbitrase → Eksplorasi → Evaluasi |
| 5 | UPL Efek per Pelanggan (Uplift) | Ditunda sampai ada pemicu | Menunggu pemicu: Data acak dari eksperimen Tahap 3–4 cukup, dan modelnya mengalahkan tabel efek per segmen. |
| 6 | AST Asisten Belanja (LLM) | Ditunda sampai ada pemicu | Menunggu pemicu: Produk, harga, stok, API izin, dan pengalaman digital stabil, serta kapasitas komputasi internal tersedia. |
| 6 | BDT Eksplorasi Adaptif (Contextual Bandit) | Ditunda sampai ada pemicu | Menunggu pemicu: NBA mengalahkan aksi tunggal, variasi aksi layak, feedback andal, dan guardrail berjalan. |
| 6 | BND Bundle Personal | Direncanakan | Belum dimulai: bangun alur Kandidat → Personalisasi → Uji |
| 6 | JRN Shopping Journey Personal | Direncanakan | Menunggu pemicu: Event digital per sesi tercatat dan aksi rekomendasi Tahap 4 terbukti bernilai. |
| 6 | OPT Optimasi Offer (MILP) | Ditunda sampai ada pemicu | Menunggu pemicu: Estimasi efek per aksi cukup andal dan heuristik terbukti meninggalkan nilai. |
| 6 | TCH Optimasi Waktu & Kanal | Direncanakan | Menunggu pemicu: Exposure log telah berjalan dan lebih dari satu kanal berizin tersedia. |

### Adi · 18 modul

Fondasi data, model skor, insight bisnis, privasi, operasi harian

| Tahap | Modul | Status | Pekerjaan berikutnya |
|---|---|---|---|
| 1 | OPS Keandalan Operasi | Sebagian dibangun | Pendaftaran jadwal dan tabel cadangan (sql/postgres/04_engine_state_backup.sql) di server mesin oleh DBA |
| 1 | PRV Privasi & Consent | Sebagian dibangun | Consent per tujuan dan opt-out dari sumber resmi App ke dim_member.marketing_consent |
| 1 | RDY Data Readiness Gate | Sudah dibangun | Pemeliharaan |
| 2 | C36 Customer 360 & Identitas | Sebagian dibangun | Pemetaan consent dan preferensi resmi |
| 2 | SEG Segmentasi Pelanggan | Sebagian dibangun | K-Means, GMM, atau HDBSCAN sebagai pembanding RFM |
| 2 | TIM Interval & Waktu Pembelian | Sebagian dibangun | Backtest akurasi pada data nyata |
| 4 | AFF Afinitas & Asosiasi Produk | Sebagian dibangun | Asosiasi produk FP-Growth atau co-occurrence |
| 4 | CLV Risiko Tidak Aktif & CLV | Sebagian dibangun | Deteksi perubahan frekuensi per member |
| 4 | LOY Benefit Non-Harga (Poin Loyalty) | Direncanakan | Menunggu pemicu: Sistem poin dapat diberikan dan dicatat per member melalui App. |
| 4 | MIN Merchandising Insight | Direncanakan | Belum dimulai: bangun alur Agregasi → Deteksi → Narasi |
| 4 | RPL Replenishment Reminder | Direncanakan | Belum dimulai: bangun alur Interval → Jatuh tempo → Eksperimen → Evaluasi |
| 4 | STO Insight Toko untuk Store Ops | Sebagian dibangun | Pola pelanggan dan peluang lokal per toko |
| 6 | PRP Purchase Propensity | Ditunda sampai ada pemicu | Menunggu pemicu: Dibangun hanya jika mengalahkan skor afinitas × interval pada backtest berbasis waktu. |
| 6 | PUR Sinyal Permintaan untuk Purchasing | Direncanakan | Menunggu pemicu: Tim Purchasing siap memakai sinyal dan memiliki pembanding forecast saat ini. |
| 6 | SBS Rekomendasi Substitusi | Direncanakan | Menunggu pemicu: Data stok store-SKU harian andal dan pasangan substitusi tervalidasi. |
| 6 | SRV Customer-Aware Service | Direncanakan | Menunggu pemicu: Kanal layanan dan aturan akses data minimum disepakati. |
| 6 | STR Personalisasi di Toko & POS | Direncanakan | Menunggu pemicu: Integrasi POS untuk menulis offer disetujui IT dan tidak mengganggu operasi kasir. |
| 6 | SUP Promo Dibiayai Supplier | Direncanakan | Menunggu pemicu: Data pendanaan supplier per promo tersedia dan dapat dihubungkan ke SKU. |

Pekerjaan dikerjakan berurutan per tahap. Modul di tahap yang belum dimulai tidak dikerjakan sebelum kriteria tahap sebelumnya terpenuhi, kecuali persiapan data yang menjadi dependensinya.

## Cara mengerjakan

Alur branch, commit, dan pull request: [06_alur_kerja_tim.md](../06_alur_kerja_tim.md). Persiapan developer: [07_onboarding_developer.md](../07_onboarding_developer.md). Setiap pull request yang menyelesaikan pekerjaan memindahkan butir dari `pending` ke `built` di katalog, lalu menjalankan `uv run hp docs` agar dokumen ini ikut diperbarui.
