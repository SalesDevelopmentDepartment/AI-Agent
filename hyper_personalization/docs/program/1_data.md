# 1. Fondasi Data & Intelligence

> Dokumen ini dihasilkan dari katalog modul (`hp/interfaces/web/engines/catalog/`) dan `config/team.json`. Jangan diubah langsung: ubah katalog, lalu jalankan `uv run hp docs`.

Memahami pelanggan dan produk. Model di lapisan ini menghasilkan skor, bukan keputusan.

Rujukan dokumen strategi: Dokumen §3–5. Jumlah modul: 12.

[Kembali ke ringkasan program](README.md)

### C36 · Customer 360 & Identitas

| | |
|---|---|
| Tahap | 2 · Data nyata & shadow |
| Status | Sudah dibangun |
| Penanggung jawab | Adi |
| Branch | `modul/c36-c360` |
| Ukuran keberhasilan | Coverage identitas atas penjualan |
| Kanal atau pemakai | Data internal |
| Bergantung pada | tidak ada |
| Dipakai oleh | AFF Afinitas & Asosiasi Produk, PPI Preferensi Personal, SOW Celah Belanja, LCO Tahap Pelanggan, MOM Misi Belanja, TIM Interval & Waktu Pembelian, PRM Personalized Promotion, CPL Contact Policy & Slot Eksperimen, SRV Customer-Aware Service, PRV Privasi & Consent |

**Pertanyaan bisnis:** Siapa pelanggan ini, di semua kartu dan nomor yang ia pakai, dan apa yang boleh kita lakukan dengan datanya?

Profil pelanggan terpadu yang menjadi kunci bagi semua mesin. Tanpa identitas yang benar, tidak ada personalisasi yang dapat diukur.

**Alur kerja**

1. **Sinkron**: Member DBWH ke dim_member.
2. **Resolusi**: Kartu dan nomor HP dinormalisasi ke satu kunci.
3. **Profil**: Fitur per member untuk semua mesin.

**Data yang dibutuhkan**

- Master member DBWH
- Transaksi POS
- Status aktivasi app

**Keluaran**

- public.dim_member di PostgreSQL
- Peta identitas kartu ke nomor HP
- Profil terpseudonimisasi

**Sudah dibangun**

- dim_member dan sinkronisasi harian dari DBWH
- Identity map kartu ke HP ternormalisasi (62…)
- Pseudonimisasi HMAC untuk semua keluaran
- Toko langganan member di toko tidak aktif (dim_store.is_active) dipindah ke toko aktif yang paling sering dikunjungi 90 hari terakhir

**Kriteria selesai Tahap 2:** Gate lolos, baseline mengalahkan pembandingnya, shadow berjalan beberapa minggu tanpa error atau pelanggaran governance, integrasi App teruji.

**Dasar kesepakatan**

- Dokumen §3 tahap 2, §4.1–4.2
- Kesepakatan: coverage identitas menjadi metrik kunci dan gate data

### RDY · Data Readiness Gate

| | |
|---|---|
| Tahap | 1 · Keandalan mesin |
| Status | Sudah dibangun |
| Penanggung jawab | Adi |
| Branch | `modul/rdy-readiness` |
| Ukuran keberhasilan | Gate lolos / gagal per siklus |
| Kanal atau pemakai | Data internal |
| Bergantung pada | tidak ada |
| Dipakai oleh | PRM Personalized Promotion, OPS Keandalan Operasi |

**Pertanyaan bisnis:** Apakah data hari ini cukup baik untuk dipakai mengambil keputusan?

Gate otomatis yang menghentikan mesin sebelum bertindak jika kualitas data di bawah batas governance.

**Alur kerja**

1. **Ukur**: Coverage, kelengkapan, imputasi.
2. **Bandingkan**: Terhadap batas governance.
3. **Putuskan**: Lanjut atau tahan.

**Data yang dibutuhkan**

- Transaksi terstandar
- Coverage identitas
- Imputasi COGS

**Keluaran**

- Status gate per siklus
- Corong audiens yang dapat dijangkau

**Sudah dibangun**

- Gate coverage identitas dan imputasi COGS
- Corong audiens consent, app aktif, push opt-in
- Laporan readiness per siklus

**Kriteria selesai Tahap 1:** Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes.

**Dasar kesepakatan**

- Dokumen §4.3 data readiness gate
- Kesepakatan: data first, mesin tidak meluncurkan apa pun tanpa gate

### SEG · Segmentasi Pelanggan

| | |
|---|---|
| Tahap | 2 · Data nyata & shadow |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/seg-segmentation` |
| Ukuran keberhasilan | Stabilitas dan daya pembeda segmen |
| Kanal atau pemakai | Data internal |
| Bergantung pada | tidak ada |
| Dipakai oleh | LCO Tahap Pelanggan, CLV Risiko Tidak Aktif & CLV, MIN Merchandising Insight |

**Pertanyaan bisnis:** Kelompok pelanggan apa saja yang kita miliki dan bagaimana perilakunya berubah?

Segmentasi berbasis recency, frequency, dan monetary sebagai baseline, lalu clustering bila terbukti menambah pembeda.

**Alur kerja**

1. **RFM**: Skor kuintil per member.
2. **Clustering**: K-Means atau HDBSCAN sebagai pembanding.
3. **Validasi**: Stabilitas antarperiode.

**Data yang dibutuhkan**

- Fitur RFM per member
- Belanja per kategori

**Keluaran**

- Segmen per member
- Strata eksperimen
- Pergeseran segmen untuk Merchandising

**Sudah dibangun**

- Segmen RFM per member, termasuk At Risk
- K-Means sebagai pembanding RFM dengan uji stabilitas 28 hari dan keterpisahan segmen (hp segments)

**Kriteria selesai Tahap 2:** Gate lolos, baseline mengalahkan pembandingnya, shadow berjalan beberapa minggu tanpa error atau pelanggaran governance, integrasi App teruji.

**Dasar kesepakatan**

- Dokumen §5.1, §11.2 urutan 1

### AFF · Afinitas & Asosiasi Produk

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/aff-affinity` |
| Ukuran keberhasilan | Lift asosiasi & akurasi backtest |
| Kanal atau pemakai | Data internal |
| Bergantung pada | C36 Customer 360 & Identitas |
| Dipakai oleh | PPI Preferensi Personal, SOW Celah Belanja, MOM Misi Belanja, PRP Purchase Propensity, PRM Personalized Promotion, CMP Produk Baru (Pelengkap + Penemuan), DSC Product Discovery, SBS Rekomendasi Substitusi, JRN Shopping Journey Personal, MIN Merchandising Insight |

**Pertanyaan bisnis:** Produk apa yang disukai tiap pelanggan, dan produk apa yang saling melengkapi atau saling menggantikan?

Afinitas kategori per member dan asosiasi antarproduk sebagai bahan rekomendasi pelengkap, substitusi, dan bundle.

**Alur kerja**

1. **Afinitas**: Porsi belanja per kategori dengan shrinkage.
2. **Asosiasi**: FP-Growth atau co-occurrence per toko.
3. **Pisahkan**: Pelengkap berbeda dari substitusi.

**Data yang dibutuhkan**

- Baris transaksi per keranjang
- Hierarki produk

**Keluaran**

- Afinitas kategori per member
- Pasangan pelengkap dan substitusi

**Sudah dibangun**

- Afinitas kategori per member yang dipakai targeting promosi
- Hubungan antar kategori: pelengkap (lift keranjang) vs substitusi (dibeli member yang sama, jarang bersamaan) (hp affinity)
- Asosiasi untuk CMP/BND dan pasangan SKU pengganti untuk SBS
- SKU pelengkap per pasangan kategori pelengkap (data_science__sku_complements.csv)
- Nama produk dari core.dim_item.item_name di data master

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Dokumen §5.2, §11.2 urutan 2

### PPI · Preferensi Personal

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/ppi-preference` |
| Ukuran keberhasilan | Kenaikan AUC model & hit rate pilihan SKU |
| Kanal atau pemakai | Data internal |
| Bergantung pada | AFF Afinitas & Asosiasi Produk, C36 Customer 360 & Identitas |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Merek, tingkat harga, dan jenis benefit apa yang cocok untuk tiap pelanggan?

Fitur preferensi bersama untuk semua mesin. Tiap bagian aktif sendiri hanya bila terbukti menambah akurasi atau hasil; selain itu tidur.

**Alur kerja**

1. **Fitur**: Kesetiaan merek, indeks harga, impor, merek sendiri, promo, online.
2. **Model**: Dipakai di model ML tiap mesin bila AUC naik signifikan.
3. **SKU**: Uji balik, lalu penantang 20%, lalu penuh bila lebih baik.
4. **Benefit**: Poin vs diskon per kelompok setelah uji PRM dan LOY selesai.

**Data yang dibutuhkan**

- Baris transaksi 365 hari
- Master item (merek, supplier, impor/lokal, berat)
- Hasil uji PRM dan LOY

**Keluaran**

- Fitur preferensi per member
- Urutan SKU sesuai preferensi
- Preferensi poin vs diskon per kelompok

**Sudah dibangun**

- Fitur per member: kesetiaan merek, indeks harga vs median kategori, preferensi impor, merek sendiri (supplier 999999 PEPITO PROJECT), kegemaran promo dan porsi online, relatif terhadap campuran kategori
- Gate fitur di model peluang, risiko, dan uplift PRM, WBK, LOY, BND, SUP: dipakai bila AUC naik >= ppi.min_auc_gain dengan batas bawah CI bootstrap > 0 dan Brier tidak memburuk; diputuskan ulang tiap siklus
- Pilihan SKU CMP/DSC: tidur -> uji balik out-of-time -> penantang ppi.sku_choice.challenger_share -> aktif penuh bila batas bawah CI lengan PPI melebihi estimasi lengan aturan
- Urutan pengganti SBS diurutkan preferensi bila uji balik lolos (batas bawah CI > 0)
- Ukuran kemasan tidur sampai data berat menutup >= ppi.pack_min_coverage penjualan
- Preferensi poin vs diskon per kelompok di ringkasan eksekutif, tidur sampai uji PRM dan LOY selesai
- Kode supplier 999999 (PEPITO PROJECT) dikeluarkan dari promo supplier

**Menunggu pihak luar**

- Data berat/isi SKU yang lengkap (saat ini sekitar 38% SKU)

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Blueprint Master Architecture: PPI Personal Preference Intelligence

### SOW · Celah Belanja

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/sow-wallet` |
| Ukuran keberhasilan | Kenaikan AUC model & hit rate pilihan kategori |
| Kanal atau pemakai | Data internal |
| Bergantung pada | AFF Afinitas & Asosiasi Produk, C36 Customer 360 & Identitas, DSC Product Discovery |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Kategori apa yang dibeli member serupa tetapi belum atau jarang dibeli pelanggan ini?

Perkiraan potensi belanja tiap member dari member serupa. Tiap bagian aktif sendiri hanya bila terbukti; selain itu tidur.

**Alur kerja**

1. **Serupa**: 50 member terdekat menurut campuran kategori dan besar belanja.
2. **Celah**: Belanja member serupa dikurangi belanja aktual per kategori.
3. **Model**: Dipakai di model ML tiap mesin bila AUC naik signifikan.
4. **Kategori**: Uji balik, lalu penantang 20%, lalu penuh bila lebih baik.

**Data yang dibutuhkan**

- Belanja per kategori 365 hari
- Frekuensi kunjungan

**Keluaran**

- Celah belanja per member dan kategori
- Fitur celah belanja per member
- Pilihan kategori penemuan
- Urutan kategori dengan celah terbesar

**Sudah dibangun**

- Member serupa: k tetangga terdekat pada campuran kategori (SVD Hellinger) plus besar belanja dan jumlah hari belanja; perkiraan = rata-rata belanja tetangga per kategori (dipotong persentil 99)
- Fitur per member: porsi dompet tergarap, log celah belanja, jumlah kategori bercelah
- Gate fitur di model peluang, risiko, dan uplift PRM, WBK, LOY, BND, SUP, sama dengan PPI
- Pilihan kategori DSC: tidur -> uji balik out-of-time sow.category_choice.horizon_days -> penantang sow.category_choice.challenger_share -> aktif penuh bila batas bawah CI lengan SOW melebihi estimasi lengan aturan
- Urutan kategori dengan celah terbesar di laporan evaluasi dan kartu UI (agregat, tanpa total rupiah karena separuh member selalu di bawah rata-rata kelompoknya)

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Blueprint Master Architecture: SOW Share of Wallet Expansion

### LCO · Tahap Pelanggan

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/lco-lifecycle` |
| Ukuran keberhasilan | Kenaikan AUC model & nilai per member kebijakan per tahap (IPS) |
| Kanal atau pemakai | Data internal |
| Bergantung pada | C36 Customer 360 & Identitas, SEG Segmentasi Pelanggan, CLV Risiko Tidak Aktif & CLV, NBA Next Best Action |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Pelanggan ini sedang di tahap mana: baru, tumbuh, matang, menurun, atau hilang?

Tahap pelanggan dari riwayat kunjungan dan tren belanja. Dipakai sebagai fitur model dan pengarah mesin per tahap hanya bila terbukti; selain itu tidur.

**Alur kerja**

1. **Tahap**: Masa member, jeda kunjungan vs kebiasaan, tren belanja 90 hari.
2. **Model**: Dipakai di model ML tiap mesin bila AUC naik signifikan.
3. **Efek**: Margin bersih vs kontrol per tahap di tiap eksperimen.
4. **Arah**: Bobot mesin per tahap aktif bila nilai IPS melebihi undian sekarang.

**Data yang dibutuhkan**

- Hari belanja 2 tahun
- Hasil eksperimen semua mesin

**Keluaran**

- Tahap per member
- Fitur tahap per member
- Efek tiap mesin per tahap
- Bobot NBA per tahap
- Sebaran dan perpindahan tahap

**Sudah dibangun**

- Tahap: hilang bila jeda >= lco.lapsed_overdue x interval pribadi dan >= lco.lapsed_min_days hari; baru bila masa member < lco.new_days; menurun bila jeda >= lco.declining_overdue x interval atau belanja 90 hari < lco.decline_ratio x 90 hari sebelumnya; tumbuh bila >= lco.grow_ratio dan >= 2 kunjungan; selain itu matang
- Fitur per member: log masa member, tren belanja, tren kunjungan, rasio jeda, kode tahap; gate sama dengan PPI dan SOW
- Tahap dicatat di mapping tiap eksperimen; laporan evaluasi memuat margin bersih vs kontrol per tahap
- Pembelajaran kebijakan NBA membandingkan segmen tahap dengan segmen RFM: bobot per tahap dipakai bila batas bawah nilai IPS melebihi nilai undian sekarang dan melebihi kebijakan RFM
- Sebaran tahap, perpindahan 91 hari, dan uji tahap (porsi yang belanja lagi) di ringkasan eksekutif

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Blueprint Master Architecture: LCO Lifecycle & Customer Value

### MOM · Misi Belanja

| | |
|---|---|
| Tahap | 5 · Next Best Action |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/mom-mission` |
| Ukuran keberhasilan | Kenaikan AUC model & kejelasan klaster (silhouette) |
| Kanal atau pemakai | Data internal |
| Bergantung pada | C36 Customer 360 & Identitas, AFF Afinitas & Asosiasi Produk |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Untuk misi apa pelanggan datang: isi ulang cepat, belanja besar, atau fokus kategori tertentu?

Tiap transaksi dikelompokkan ke satu misi belanja; campuran misi per member dipakai mesin hanya bila terbukti; selain itu tidur.

**Alur kerja**

1. **Keranjang**: Komposisi kategori, besar belanja, jumlah item, jam, akhir pekan.
2. **Misi**: Dikelompokkan otomatis; jumlah misi dipilih dari kejelasan klaster.
3. **Model**: Dipakai di model ML tiap mesin bila AUC naik signifikan.

**Data yang dibutuhkan**

- Transaksi member 180 hari: isi keranjang, besar belanja, jam, hari

**Keluaran**

- Misi per transaksi
- Campuran misi per member
- Profil misi: porsi, belanja, jam ramai

**Sudah dibangun**

- Misi per transaksi: KMeans pada komposisi kategori (SVD) plus besar belanja, jumlah item, jam, dan akhir pekan; jumlah misi mom.k_min s.d. mom.k_max dipilih dari silhouette; nama misi otomatis
- Fitur per member: porsi isi ulang cepat, porsi belanja besar, keragaman misi, log belanja median, porsi akhir pekan; gate sama dengan PPI, SOW, dan LCO
- Profil misi di laporan evaluasi, ringkasan eksekutif, dan kartu UI (agregat)
- Tidur bila transaksi member kurang dari mom.min_trips

**Kriteria selesai Tahap 5:** Dalam eksperimen, kebijakan NBA mengalahkan kebijakan satu-aksi terbaik dari Tahap 4.

**Dasar kesepakatan**

- Blueprint Master Architecture: MOM Mission & Occasion

### TIM · Interval & Waktu Pembelian

| | |
|---|---|
| Tahap | 2 · Data nyata & shadow |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/tim-timing` |
| Ukuran keberhasilan | Akurasi prediksi interval (backtest) |
| Kanal atau pemakai | Data internal |
| Bergantung pada | C36 Customer 360 & Identitas |
| Dipakai oleh | PRP Purchase Propensity, PRM Personalized Promotion, BIA Buy It Again, RPL Replenishment Reminder |

**Pertanyaan bisnis:** Kapan pelanggan biasanya membeli ulang suatu kategori, dan apakah ia sudah lewat jadwalnya?

Estimasi interval beli per member dan kategori dengan shrinkage hierarkis. Prediksi ini tidak diklaim sebagai pengetahuan tentang stok di rumah pelanggan.

**Alur kerja**

1. **Interval**: Median interval per member-kategori.
2. **Shrinkage**: Ditarik ke pola kategori bila data sedikit.
3. **Jatuh tempo**: Bobot overdue untuk targeting.

**Data yang dibutuhkan**

- Riwayat pembelian per member-kategori

**Keluaran**

- Interval dan rasio keterlambatan per member
- Sinyal jatuh tempo untuk pengingat

**Sudah dibangun**

- Interval dengan shrinkage hierarkis
- Bobot overdue gain di skor targeting
- Backtest prediksi tanggal beli berikutnya: shrinkage vs median mentah vs median populasi (hp backtest-timing)
- Survival Kaplan-Meier (median sisa waktu) dibandingkan pada backtest yang sama (hp backtest-timing)

**Kriteria selesai Tahap 2:** Gate lolos, baseline mengalahkan pembandingnya, shadow berjalan beberapa minggu tanpa error atau pelanggaran governance, integrasi App teruji.

**Dasar kesepakatan**

- Dokumen §2.3, §5.1, §11.2 urutan 4

### CLV · Risiko Tidak Aktif & CLV

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/clv-churn` |
| Ukuran keberhasilan | Presisi deteksi & kalibrasi CLV |
| Kanal atau pemakai | Data internal |
| Bergantung pada | SEG Segmentasi Pelanggan |
| Dipakai oleh | LCO Tahap Pelanggan, WBK Win-back, EXE Customer Economics untuk Manajemen |

**Pertanyaan bisnis:** Pelanggan mana yang mulai menjauh dan berapa nilai ekonominya ke depan?

Deteksi penurunan frekuensi relatif terhadap pola pelanggan sendiri, lalu nilai seumur hidup untuk memprioritaskan retensi.

**Alur kerja**

1. **Deteksi**: Perubahan frekuensi.
2. **Nilai**: BG/NBD + Gamma-Gamma bila mengalahkan baseline.
3. **Prioritas**: Masukan untuk win-back.

**Data yang dibutuhkan**

- Segmen RFM
- Frekuensi kunjungan per periode

**Keluaran**

- Skor risiko tidak aktif
- Estimasi nilai pelanggan

**Sudah dibangun**

- Segmen At Risk dari RFM
- Deteksi penurunan frekuensi per member (uji Poisson 90 vs 275 hari)
- Perkiraan nilai 90 hari dan peluang masih aktif, dengan backtest vs pembanding naif (hp clv)
- BG/NBD + Gamma-Gamma dibandingkan pada backtest yang sama; model terbaik dipilih otomatis (hp clv)

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Dokumen §2.6, §5.1, §11.2 urutan 5

### PRP · Purchase Propensity

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/prp-propensity` |
| Ukuran keberhasilan | AUC & kalibrasi pada validasi berbasis waktu |
| Kanal atau pemakai | Data internal |
| Bergantung pada | AFF Afinitas & Asosiasi Produk, TIM Interval & Waktu Pembelian |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Seberapa besar kemungkinan pelanggan membeli kategori tertentu dalam horizon tertentu?

Model probabilitas beli. Propensity tidak sama dengan dampak promosi, sehingga model ini tidak pernah memutuskan diskon sendiri.

**Alur kerja**

1. **Label**: Membeli kategori dalam horizon tertentu.
2. **Model**: Logistic baseline, lalu LightGBM atau CatBoost.
3. **Bandingkan**: Harus mengalahkan afinitas × interval.

**Data yang dibutuhkan**

- Fitur point-in-time per member-kategori

**Keluaran**

- Probabilitas beli per member-kategori

**Sudah dibangun**

- Regresi logistik peluang beli kategori 28 hari dengan backtest berbasis waktu vs skor mesin (hp backtest-propensity)
- Kalibrasi Platt per kategori dengan Brier score mentah vs kalibrasi
- Opsi governance propensity_exclusion: member dengan peluang terkalibrasi di atas ambang dikeluarkan dari promosi (near_certain_buyer)

**Menunggu pihak luar**

- Hasil eksperimen nyata setelah pilot live

**Pemicu untuk mulai:** Dibangun hanya jika mengalahkan skor afinitas × interval pada backtest berbasis waktu.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §5.1, §5.5, §11.2 urutan 3
- Kesepakatan: model kompleks ditunda sampai baseline terkalahkan

### UPL · Efek per Pelanggan (Uplift)

| | |
|---|---|
| Tahap | 5 · Next Best Action |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/upl-uplift` |
| Ukuran keberhasilan | Qini / uplift gain pada data acak |
| Kanal atau pemakai | Data internal |
| Bergantung pada | EXP Mesin Eksperimen |
| Dipakai oleh | OPT Optimasi Offer (MILP) |

**Pertanyaan bisnis:** Untuk pelanggan dengan karakteristik ini, seberapa besar tindakan benar-benar mengubah belanjanya?

Estimasi efek tambahan per pelanggan dari data eksperimen acak. Dipakai hanya jika lebih baik dari tabel efek per segmen.

**Alur kerja**

1. **Data acak**: Hanya dari eksperimen.
2. **Model**: T, X, atau R-learner, causal forest.
3. **Uji**: Harus mengalahkan tabel segmen.

**Data yang dibutuhkan**

- Assignment dan outcome dari eksperimen Tahap 3–4
- Fitur pra-perlakuan

**Keluaran**

- Estimasi efek per pelanggan per aksi

**Sudah dibangun**

- T-learner dari outcome eksperimen acak semua mesin, dibanding tabel efek segmen dengan koefisien Qini pada data uji (hp learn-policy)

**Menunggu pihak luar**

- Hasil eksperimen nyata setelah pilot live

**Pemicu untuk mulai:** Data acak dari eksperimen Tahap 3–4 cukup, dan modelnya mengalahkan tabel efek per segmen.

**Kriteria selesai Tahap 5:** Dalam eksperimen, kebijakan NBA mengalahkan kebijakan satu-aksi terbaik dari Tahap 4.

**Dasar kesepakatan**

- Dokumen §5.3, §5.5, §11.2 urutan 6
- Kesepakatan: uplift ditunda sampai data heterogenitas cukup
