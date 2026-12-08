# 2. Mesin Aksi

> Dokumen ini dihasilkan dari katalog modul (`hp/interfaces/web/engines/catalog/`) dan `config/team.json`. Jangan diubah langsung: ubah katalog, lalu jalankan `uv run hp docs`.

Setiap mesin memutuskan satu jenis tindakan dan wajib membuktikan nilainya lewat eksperimen sebelum masuk produksi.

Rujukan dokumen strategi: Dokumen §2, §8.1. Jumlah modul: 12.

[Kembali ke ringkasan program](README.md)

### PRM · Personalized Promotion

| | |
|---|---|
| Tahap | 3 · Pilot live voucher |
| Status | Aktif · shadow |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/prm-promotion` |
| Ukuran keberhasilan | Incremental net contribution per member target |
| Kanal atau pemakai | In-app offer |
| Bergantung pada | C36 Customer 360 & Identitas, RDY Data Readiness Gate, AFF Afinitas & Asosiasi Produk, TIM Interval & Waktu Pembelian, EXP Mesin Eksperimen |
| Dipakai oleh | LOY Benefit Non-Harga (Poin Loyalty), SUP Promo Dibiayai Supplier, AVR Pemulihan Stok, NBA Next Best Action, APP Aktivasi In-App, STO Insight Toko untuk Store Ops, FAI Fairness Monitor |

**Pertanyaan bisnis:** SKU apa yang layak didorong untuk tiap member, kapan, dengan diskon berapa, dan apakah hasilnya terbukti menambah keuntungan?

Bertahap untuk 1 SKU yang paling sering dibeli tiap member saat ia melewati jadwal beli SKU itu: pengingat tanpa diskon dulu, voucher diskon hanya bila belum membeli. Semua member diuji dalam satu eksperimen terkontrol; promo hanya diteruskan jika terbukti menambah kontribusi bersih.

**Alur kerja**

1. **Data**: Transaksi member dipetakan ke identitas (kartu atau nomor HP).
2. **Audiens**: Member yang dapat dijangkau dan memenuhi syarat aktivitas.
3. **SKU favorit**: SKU yang paling sering dibeli tiap member (hari beli terbanyak, minimal 3 hari dalam 12 bulan).
4. **Peluang beli**: Fase 1: model gradient boosting memperkirakan peluang member membeli SKU favoritnya dalam 14 hari tanpa penawaran; yang hampir pasti membeli sendiri atau hampir pasti tidak membeli tidak disentuh.
5. **Uplift**: Fase 2 (otomatis setelah uji Fase 1 selesai): model uplift dari data uji acak memilih member yang diperkirakan terdorong oleh penawaran.
6. **Bandit diskon**: Fase 3 (otomatis setelah uji Fase 2 selesai): 5/10/15% dijalankan bersamaan, porsinya digeser Thompson sampling ke diskon dengan margin bersih terbaik.
7. **Pengingat**: Langkah 1: pengingat SKU rutin tanpa diskon (fungsi RPL yang digabung ke PRM).
8. **Diskon**: Langkah 2 setelah ladder_days: voucher hanya untuk yang belum membeli SKU itu; diskon terkecil yang menjaga margin floor SKU.
9. **Detektabilitas**: Apakah efek realistis cukup besar untuk dibuktikan.
10. **Keputusan**: Tingkat diskon dan desain eksperimen terpilih; semua SKU personal diuji dalam satu eksperimen gabungan.
11. **Eksekusi**: Paket tindakan untuk App, Store Ops, Finance, dan manajemen.
12. **Evaluasi**: Scale up, redesign, atau hentikan berdasarkan bukti.

**Data yang dibutuhkan**

- Transaksi member (core.fact_sales)
- Master member & identitas
- Produk, toko, stok harian

**Keluaran**

- Daftar voucher per member berisi 1 SKU untuk App
- Rencana stok per toko x SKU
- Eksposur diskon untuk Finance
- Ringkasan keputusan untuk manajemen

**Sudah dibangun**

- Perencanaan siklus dan gate detektabilitas
- Eksperimen 2 cohort dengan aturan keputusan
- Paket tindakan per tim
- Shadow mode pada data nyata
- Mode simulasi: respons member terhadap voucher direkayasa di atas transaksi nyata (dikalibrasi dari promo historis), run harian hp daily --simulate dengan status terpisah di outputs/simulation
- Pembuktian untuk manajemen (uv run hp sim-proof): mesin dibandingkan dengan promo massal, acak, dan bertarget tanpa uji pada empat skenario, ketepatan keputusan, dan uji deteksi pada data nyata
- Tab Bukti simulasi di UI: grafik perbandingan strategi, ketepatan keputusan, uji deteksi, dan perkembangan run harian simulasi, ditarik dari cadangan PostgreSQL
- Gate batas atas efek voucher: kandidat yang mustahil terbukti (satu kunjungan tambahan per member pun tidak mencapai MDE) tidak diluncurkan
- Voucher SKU personal (offer.unit sku): 1 SKU favorit per member, hanya saat telat dari jadwal belinya, diskon dan margin per SKU, rencana stok per toko x SKU, respons simulasi dihitung per SKU
- Bertahap (promotion.ladder_days): pengingat SKU dulu, voucher hanya untuk yang belum membeli SKU itu; diukur 60 hari agar pembelian yang hanya dimajukan tidak terhitung sebagai tambahan
- Fase 1 ML: HistGradientBoostingClassifier peluang beli SKU favorit 14 hari, dilatih dari 3 titik waktu riwayat, divalidasi di luar waktu (AUC, Brier); dipakai bila AUC >= governance prm_ml.min_auc, bila tidak kembali ke aturan telat >= 1,0x
- Fase 2 ML: T-learner gradient boosting atas margin bersih dari uji acak PRM yang selesai, validasi silang (separuh atas harus lebih untung dari separuh bawah); 10% eksplorasi acak tetap disisakan
- Fase 3 ML: Thompson sampling atas 5/10/15% per member, hasil per tingkat diskon masuk registri dan memperbarui porsi putaran berikutnya (maks. prm_ml.bandit_rounds putaran)
- Perpindahan fase otomatis dari registri model; fase baru diperlakukan sebagai kandidat baru kecuali ada penghentian guardrail
- Model peluang beli dilatih dari member App ditambah sampel member non-App (prm_ml.train_non_app_permille); penawaran tetap hanya ke member App
- Juara-penantang: kebijakan pemenang terus berjalan di produksi, fase berikutnya diuji pada prm_ml.challenger_share member; menggantikan juara hanya bila batas bawah efeknya melebihi estimasi juara, kebijakan lama dipensiunkan dan tetap di registri
- Pengecekan awal di evaluasi gelombang 1: model fase berikutnya dilatih dari data yang ada dan hasilnya dilaporkan (kemungkinan lolos atau belum); tidak meluncurkan uji tambahan

**Menunggu pihak luar**

- Integrasi App oleh vendor (spesifikasi docs/12)
- Pilot live pertama

**Kriteria selesai Tahap 3:** Satu siklus selesai dengan keputusan yang valid secara statistik, apa pun hasilnya, dengan exposure tercatat dan tanpa kontaminasi.

**Dasar kesepakatan**

- Dokumen §2.2, §11.1 pilot pertama
- Kesepakatan: metodologi eksperimen terkunci, mesin memutuskan dan tim mengeksekusi

### BIA · Buy It Again

| | |
|---|---|
| Tahap | 3 · Pilot live voucher |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/bia-bia` |
| Ukuran keberhasilan | Hit rate vs rekomendasi populer |
| Kanal atau pemakai | In-app recommendation |
| Bergantung pada | TIM Interval & Waktu Pembelian |
| Dipakai oleh | APP Aktivasi In-App |

**Pertanyaan bisnis:** Produk apa yang paling mungkin dibeli ulang oleh pelanggan ini dalam kunjungan berikutnya?

Daftar beli ulang personal, baseline terkuat untuk grocery. Tampil untuk semua kelompok eksperimen sehingga tidak mencemari pengukuran promosi.

**Alur kerja**

1. **Kandidat**: SKU yang pernah dibeli berulang.
2. **Urutkan**: Frekuensi dan jatuh tempo.
3. **Tampilkan**: Sama untuk treatment dan kontrol.

**Data yang dibutuhkan**

- Riwayat SKU per member
- Interval pembelian
- Stok

**Keluaran**

- Daftar Buy It Again per member untuk App

**Sudah dibangun**

- Daftar Buy It Again per member di paket App
- Backtest berjalan vs rekomendasi populer: 8 titik potong dua mingguan, half-life dipilih di periode tuning lalu diuji di periode setelahnya, CI dengan SE per member (uv run hp backtest-bia)
- Hasil backtest di halaman modul
- Mesin mengulang backtest setiap 28 hari dan daftar Buy It Again di paket App memakai half-life terpilih
- Holdout Buy It Again (governance bia_holdout_share): sebagian account tidak diberi rekomendasi, nilainya diukur di laporan evaluasi

**Menunggu pihak luar**

- Integrasi App oleh vendor (spesifikasi docs/12)

**Kriteria selesai Tahap 3:** Satu siklus selesai dengan keputusan yang valid secara statistik, apa pun hasilnya, dengan exposure tercatat dan tanpa kontaminasi.

**Dasar kesepakatan**

- Dokumen §2.1
- Kesepakatan: baseline terkuat grocery; SKU uji tidak dikeluarkan dari Buy It Again

### RPL · Replenishment Reminder

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/rpl-replenishment` |
| Ukuran keberhasilan | Incremental repeat purchase & contribution |
| Kanal atau pemakai | In-app notification |
| Bergantung pada | TIM Interval & Waktu Pembelian, EXP Mesin Eksperimen, CPL Contact Policy & Slot Eksperimen |
| Dipakai oleh | NBA Next Best Action |

**Pertanyaan bisnis:** Kapan member perlu diingatkan untuk membeli ulang produk rutinnya, tanpa perlu diskon?

Digabung ke PRM sebagai langkah 1 (pengingat SKU tanpa diskon sebelum voucher). Mesin terpisah dipensiunkan lewat governance retired_programs agar tidak berebut member dengan PRM.

**Alur kerja**

1. **Interval**: Estimasi interval beli per member dengan shrinkage.
2. **Jatuh tempo**: Member yang mendekati jadwal beli.
3. **Eksperimen**: Pengingat vs kontrol.
4. **Evaluasi**: Nilai tambah pengingat.

**Data yang dibutuhkan**

- Interval pembelian per member-kategori
- Riwayat SKU rutin
- Ketersediaan stok

**Keluaran**

- Daftar pengingat per member
- Rencana stok SKU rutin

**Sudah dibangun**

- Target: pembeli rutin kategori (minimal 4 hari beli setahun) yang berada di 0,7-1,5x jarak beli biasanya; skor = afinitas x bobot jatuh tempo
- Pengingat tanpa diskon lewat notifikasi in-app atau push (TCH); eksposur diskon nol
- Efek realistis = batas atas (satu pembelian tambahan, tanpa biaya diskon) x asumsi porsi terdorong
- Langkah replenishment di run harian dan porsi NBA, termasuk mode simulasi
- SKU rutin per member di payload dan cek ketersediaan di toko utama (routine_sku, routine_sku_in_stock)
- Model respons simulasi untuk pengingat tanpa diskon (reminder_log_odds per skenario, biaya nol)

**Menunggu pihak luar**

- Integrasi App oleh vendor (spesifikasi docs/12)

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Dokumen §2.3, §8.1 send a reminder
- Kesepakatan: aksi tanpa diskon yang paling murah, Tahap 4

### WBK · Win-back

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/wbk-winback` |
| Ukuran keberhasilan | Incremental net contribution per member target |
| Kanal atau pemakai | In-app offer |
| Bergantung pada | CLV Risiko Tidak Aktif & CLV, EXP Mesin Eksperimen, CPL Contact Policy & Slot Eksperimen |
| Dipakai oleh | NBA Next Best Action |

**Pertanyaan bisnis:** Member mana yang mulai menjauh dan intervensi apa yang paling efektif untuk mengembalikannya?

Mengenali member yang sudah melewati jarak kunjungan biasanya dan menguji voucher belanja sebagai eksperimen terkontrol. Diteruskan hanya jika terbukti menambah kontribusi bersih.

**Alur kerja**

1. **Deteksi**: Hari sejak kunjungan terakhir dibanding jarak kunjungan khas member (30-180 hari).
2. **Prioritas**: Model peluang kembali memilih member yang masih bisa diajak kembali; tanpa model, skor = seberapa lewat jarak kunjungan x nilai kontribusi 12 bulan.
3. **Penawaran**: Voucher belanja semua kategori, diskon terkecil yang menjaga margin, dengan batas potongan.
4. **Eksperimen**: Desain dua kohort yang sama dengan PRM; kunci kontak dibagi dengan PRM.
5. **Evaluasi**: Scale up, redesign, atau hentikan berdasarkan kontribusi bersih.

**Data yang dibutuhkan**

- Transaksi member (core.fact_sales)
- Jarak kunjungan dan nilai belanja per member
- Margin toko

**Keluaran**

- Daftar voucher win-back untuk App
- Eksposur diskon untuk Finance
- Ringkasan keputusan untuk manajemen

**Sudah dibangun**

- Deteksi member yang mulai menjauh dan skor prioritas berbobot nilai
- Perencanaan siklus: tingkat diskon, desain, dan gate detektabilitas memakai aturan PRM
- Voucher belanja semua kategori dengan batas potongan dari governance (winback.max_discount_rp)
- Satu aksi per member lintas mesin: PRM dan WBK saling membaca kunci kontak
- Langkah winback di run harian, termasuk mode simulasi (outputs/simulation_winback)
- Laporan pembuktian sim-proof: WBK dibandingkan dengan promo massal, acak, dan bertarget tanpa uji pada populasi member yang mulai menjauh
- Halaman mesin di UI: ringkasan keputusan, audiens yang mulai menjauh, evaluasi tingkat diskon dengan batas atas, dan riwayat
- Lengan pesan tanpa voucher untuk 30% penerima (config arms), dibandingkan dengan voucher dan kontrol di laporan evaluasi
- Kelompok member: nilai 12 bulan (tinggi/sedang/rendah) x kedalaman menghilang terhadap irama sendiri (awal 1,5-3x, jauh 3-6x, sangat jauh >6x)
- Bertahap: pesan tanpa voucher ke semua penerima, voucher setelah ladder_days hanya untuk yang belum kembali; nilai voucher maks. = voucher_share_of_6m_margin x perkiraan margin 6 bulan member, dibatasi max_discount_rp, di bawah min_voucher_rp cukup pesan, anggaran per siklus budget_per_cycle_rp
- Diukur dengan margin bersih 90 hari dan kunjungan kedua dalam 60 hari; laporan subsidi silang per kelompok, kelompok yang jelas rugi dikeluarkan dari rollout produksi
- Rollout produksi juga bertahap (pesan lalu voucher untuk yang belum kembali); voucher langkah 2 masuk pemantauan funnel dan berlaku tepat pada hari ke-ladder_days
- Fase 1 ML: HistGradientBoostingClassifier peluang kembali 60 hari tanpa voucher, dilatih dari member App dan sampel non-App, member yang sedang menerima tawaran tidak dipakai sebagai contoh; divalidasi di luar waktu, dipakai bila AUC >= wbk_ml.min_auc; zona p_min-p_max membuang yang pasti kembali dan yang sudah hilang
- Fase 2 ML: T-learner atas margin bersih dari uji acak WBK yang selesai; Fase 3 ML: Thompson sampling atas 10/15%; perpindahan fase, juara-penantang, dan pengecekan awal sama dengan PRM
- Fase 1b waktu kirim (survival): tidur sampai member berritme teratur >= wbk_ml.timing.wake_share dan >= wake_min member, tidur lagi bila di bawah sleep_share dua siklus berturut-turut; saat bangun model waktu-kembali dilatih dengan penanda perlakuan, diuji pada challenger_share member melawan aturan 1,5x, dipakai untuk semua member hanya bila batas bawah efeknya melebihi aturan

**Menunggu pihak luar**

- Integrasi App oleh vendor (spesifikasi docs/12)
- Budget per siklus (winback.budget_per_cycle_rp) dari manajemen

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Dokumen §2.6, §8.1 win-back
- Kesepakatan: Tahap 4

### CMP · Produk Baru (Pelengkap + Penemuan)

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/cmp-complement` |
| Ukuran keberhasilan | Incremental net contribution per member target |
| Kanal atau pemakai | In-app offer |
| Bergantung pada | AFF Afinitas & Asosiasi Produk, EXP Mesin Eksperimen, CPL Contact Policy & Slot Eksperimen |
| Dipakai oleh | BND Bundle Personal, NBA Next Best Action |

**Pertanyaan bisnis:** Produk apa yang belum dibeli member di PEPITO tetapi layak ditawarkan, dan apakah tawaran itu menambah keuntungan?

Voucher 1 SKU dari kategori yang belum pernah dibeli member. Lapis 1 pelengkap: kategori yang sering ada di satu struk dengan belanja rutinnya. Lapis 2 penemuan (DSC) hanya bila pelengkap tidak ada: kategori yang disukai pembeli dengan pola serupa. Satu eksperimen terkontrol untuk semua member.

**Alur kerja**

1. **Jangkar**: Kategori dari seluruh belanja rutin member, bukan satu barang.
2. **Pelengkap**: Kategori yang paling kuat dibeli satu struk dengan jangkar dan belum pernah dibeli member.
3. **Penemuan**: Bila tidak ada pelengkap: kategori yang disukai pembeli serupa (lapis kedua).
4. **SKU**: SKU terlaris kategori itu di antara pembeli jangkar, ada di toko member, margin lolos.
5. **Waktu**: Dikirim saat member mendekati jadwal belanja berikutnya.
6. **Evaluasi**: Kontribusi bersih seluruh belanja 60 hari, kebiasaan beli ulang, hasil per kelompok.

**Data yang dibutuhkan**

- Keranjang transaksi (co-occurrence kategori)
- Belanja rutin member (SKU minimal 3 hari beli)
- Kemiripan kategori antar pembeli
- Margin SKU dan stok toko

**Keluaran**

- Daftar voucher per member berisi 1 SKU untuk App
- Rencana stok per toko x SKU
- Hasil per sumber dan per kelompok keranjang

**Sudah dibangun**

- Asosiasi kategori dari keranjang (support, confidence, lift); kekuatan pelengkap = peluang minimal satu jangkar memicu
- Lapis penemuan dari kemiripan kategori (kosinus) hanya untuk member tanpa pelengkap
- Voucher 1 SKU per member; SKU cadangan bila toko tidak menjual SKU teratas atau marginnya tidak lolos
- Syarat waktu: rasio jarak kunjungan 0,5-1,5 (governance new_product di config CMP)
- Satu uji gabungan; tingkat diskon 5 lalu 10 lalu 15% mengikuti margin SKU; tanpa langkah pengingat
- Efek realistis = batas atas voucher SKU x asumsi porsi terdorong (governance complement)
- Laporan kebiasaan (beli kategori baru di 2 hari berbeda), hasil per sumber dan per kelompok keranjang tetap/bervariasi
- Kelompok yang terbukti merugi dikeluarkan otomatis saat diteruskan ke produksi
- DSC dipensiunkan sebagai mesin terpisah lewat governance retired_programs

**Menunggu pihak luar**

- Integrasi App oleh vendor (spesifikasi docs/12)

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Dokumen §2.1, §5.2, §8.1 recommend a complement
- Kesepakatan: CMP dan DSC digabung berlapis, CMP didahulukan

### DSC · Product Discovery

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/dsc-discovery` |
| Ukuran keberhasilan | Incremental net contribution per member target |
| Kanal atau pemakai | In-app offer |
| Bergantung pada | AFF Afinitas & Asosiasi Produk, EXP Mesin Eksperimen, CPL Contact Policy & Slot Eksperimen |
| Dipakai oleh | SOW Celah Belanja, NBA Next Best Action |

**Pertanyaan bisnis:** Produk baru apa yang kemungkinan disukai member tetapi belum pernah dibelinya?

Digabung ke CMP sebagai lapis kedua (dipakai hanya bila member tidak punya pelengkap). Mesin terpisah dipensiunkan lewat governance retired_programs agar tidak berebut member dengan CMP.

**Alur kerja**

1. **Kemiripan**: Kemiripan kategori dari member yang membeli keduanya (kosinus).
2. **Skor**: Porsi belanja member x kemiripan kategorinya dengan kategori tujuan.
3. **Target**: Belum membeli kategori tujuan dalam 12 bulan, skor tertinggi.
4. **Eksperimen**: Desain dan aturan keputusan sama dengan PRM.
5. **Evaluasi**: Kontribusi bersih.

**Data yang dibutuhkan**

- Porsi belanja kategori per member (12 bulan)
- Kemiripan kategori antar member
- Margin kategori

**Keluaran**

- Daftar voucher discovery untuk App
- Kategori dengan potensi penetrasi

**Sudah dibangun**

- Matriks porsi belanja kategori dan kemiripan kategori (kosinus)
- Perencanaan per kategori tujuan memakai evaluasi kandidat PRM; efek realistis = batas atas x asumsi porsi terdorong (governance discovery)
- Langkah discovery di run harian, termasuk mode simulasi (outputs/simulation_discovery)
- Saran merek per member di payload (brand_hint): merek yang sudah dibeli member dan tersedia di kategori baru, atau merek terpopuler
- Bagian DSC di laporan sim-proof dan halaman UI (ringkasan, audiens, evaluasi kandidat, riwayat)
- Nama produk dari core.dim_item.item_name tersedia di data master

**Menunggu pihak luar**

- Integrasi App oleh vendor (spesifikasi docs/12)

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Dokumen §2.1, §5.2 collaborative & content-based
- Kesepakatan: Tahap 4, mengatasi masalah rekomendasi yang sudah jelas

### LOY · Benefit Non-Harga (Poin Loyalty)

| | |
|---|---|
| Tahap | 4 · Multi-aksi |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/loy-loyalty` |
| Ukuran keberhasilan | Incremental contribution vs voucher diskon |
| Kanal atau pemakai | In-app offer |
| Bergantung pada | PRM Personalized Promotion, EXP Mesin Eksperimen, CPL Contact Policy & Slot Eksperimen |
| Dipakai oleh | NBA Next Best Action |

**Pertanyaan bisnis:** Untuk pelanggan yang tetap membeli tanpa diskon, benefit non-harga apa yang menjaga loyalitasnya tanpa membakar margin?

Poin untuk SKU favorit member yang hampir pasti membeli tetapi mulai goyah, sebagai pengganti diskon. Lapisan pencegahan sebelum WBK.

**Alur kerja**

1. **Seleksi**: Peluang beli SKU favorit > p_max PRM dan risiko menjauh 90 hari di atas ambang.
2. **Benefit**: Poin 3% atau 5% untuk SKU favorit; biaya = poin x porsi yang ditukar.
3. **Eksperimen**: Benefit vs voucher vs kontrol.
4. **Evaluasi**: Kontribusi bersih.

**Data yang dibutuhkan**

- Sistem poin loyalty
- Hasil eksperimen voucher per segmen

**Keluaran**

- Daftar penerima benefit non-harga
- Biaya poin untuk Finance

**Sudah dibangun**

- Poin sebagai pengganti diskon untuk pembeli rutin yang mendekati jadwal belinya (targeting RPL)
- Biaya poin = persen poin x porsi poin yang ditukar (governance loyalty.redemption_share)
- Kolom benefit=points di payload dan instruksi di paket tindakan; langkah loyalty di run harian dan NBA
- Uji tiga lengan: poin vs voucher diskon vs kontrol (config arms), selisih poin dan voucher dilaporkan
- Model respons simulasi untuk poin: nilai yang dirasakan dan biaya poin terpisah (points_perceived_value, points_cost_ratio)
- Level SKU favorit (offer.unit sku): 1 SKU per member, margin floor dihitung dari poin x porsi ditukar, diukur 90 hari (14 hari perlakuan + 76 hari)
- Fase 1 ML: peluang beli dari model PRM (> prm_ml.p_max) dan HistGradientBoostingClassifier risiko menjauh 90 hari (label = status menjauh versi WBK), dilatih dari member App dan sampel non-App; poin hanya bila risiko >= loy_ml.risk_ratio x rata-rata; tanpa model, aturan dekat jadwal 0,7-1,5x
- Fase 2 ML: T-learner atas margin bersih uji poin; Fase 3 ML: Thompson sampling 3/5%; perpindahan fase, juara-penantang, dan pengecekan awal sama dengan PRM

**Menunggu pihak luar**

- Sistem poin di App dan pencatatan poin per member
- Hasil eksperimen nyata setelah pilot live

**Pemicu untuk mulai:** Sistem poin dapat diberikan dan dicatat per member melalui App.

**Kriteria selesai Tahap 4:** Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out.

**Dasar kesepakatan**

- Dokumen §8.1 give an offer (loyalty point), §8.3 propensity tinggi uplift rendah
- Kesepakatan: action catalog Tahap 4

### SBS · Rekomendasi Substitusi

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/sbs-substitute` |
| Ukuran keberhasilan | Penyelamatan penjualan saat stockout |
| Kanal atau pemakai | In-app recommendation |
| Bergantung pada | AFF Afinitas & Asosiasi Produk, EXP Mesin Eksperimen |
| Dipakai oleh | AVR Pemulihan Stok |

**Pertanyaan bisnis:** Saat produk pilihan pelanggan habis atau kurang sesuai, alternatif apa yang paling tepat?

Menawarkan pengganti yang relevan, bukan pelengkap. SKU yang stoknya rendah tidak direkomendasikan.

**Alur kerja**

1. **Deteksi**: SKU tidak tersedia atau ditolak.
2. **Kandidat**: Substitusi dengan atribut serupa.
3. **Uji**: Substitusi vs tanpa rekomendasi.

**Data yang dibutuhkan**

- Pasangan substitusi
- Stok store-SKU harian
- Preferensi merek

**Keluaran**

- Alternatif per SKU per member

**Sudah dibangun**

- Pasangan SKU pengganti per kategori: sering dibeli bergantian oleh member yang sama, jarang dalam satu keranjang
- Tiga alternatif untuk SKU favorit setiap member; SKU yang stoknya habis dibuang bila data stok tersedia (hp substitutes)
- Backtest: ketepatan alternatif saat member pindah SKU vs SKU terpopuler di kategori (hp backtest-substitute)
- Preferensi merek yang sama untuk pasangan pengganti (same_brand_boost) dengan pembanding di backtest
- Data stok harian per toko-SKU tervalidasi 8 Des 2026: lengkap 55 toko, akurat bila stok bertanggal X dibaca sebagai stok awal hari X (78,5% penjualan cocok dengan perubahan stok)
- Nama SKU dan nama pengganti (sku_name, substitute_name) di daftar pengganti untuk App
- Penawaran pengganti saat favorit kosong dijalankan sebagai mesin AVR (pemulihan stok)

**Menunggu pihak luar**

- Integrasi App oleh vendor (spesifikasi docs/12)

**Pemicu untuk mulai:** Integrasi App untuk menampilkan alternatif saat SKU tidak tersedia.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §5.2 substitution, §8.1 recommend a substitute, §8.3 stok rendah

### BND · Bundle Personal

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/bnd-bundle` |
| Ukuran keberhasilan | Incremental net contribution per member target |
| Kanal atau pemakai | In-app offer |
| Bergantung pada | CMP Produk Baru (Pelengkap + Penemuan), EXP Mesin Eksperimen |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Kombinasi produk apa yang paling bernilai bagi pelanggan ini dan tetap aman untuk margin?

Diskon kategori kedua bila dibeli bersama kategori jangkar dalam satu transaksi, untuk member yang membeli keduanya tetapi jarang dalam keranjang yang sama, sebagai eksperimen terkontrol.

**Alur kerja**

1. **Kandidat**: Pasangan kategori dari asosiasi keranjang.
2. **Target**: Model menebak peluang beli bersama 14 hari tanpa offer; yang pasti dan yang mustahil tidak ditawari. Tanpa model: jangkar 90 hari, jarang bersamaan.
3. **Penawaran**: Diskon kategori kedua bila dibeli bersama jangkar dalam satu transaksi.
4. **Uji**: Desain dan aturan keputusan sama dengan PRM.

**Data yang dibutuhkan**

- Pasangan pelengkap (asosiasi CMP)
- Riwayat keranjang member
- Margin kategori

**Keluaran**

- Daftar voucher bundle untuk App dan aturan POS
- Usulan bundle untuk Merchandising

**Sudah dibangun**

- Tingkat beli bersama per member (porsi kunjungan jangkar yang juga memuat kategori kedua)
- Perencanaan per pasangan memakai evaluasi kandidat PRM; batas atas tanpa kunjungan baru (bundle menambah isi keranjang, bukan kunjungan)
- Kolom bundle_with di payload dan instruksi POS di paket tindakan
- Langkah bundle di run harian, termasuk mode simulasi (outputs/simulation_bundle)
- Pasangan SKU paket dan harga paket vs harga normal di payload (bundle_skus, bundle_price)
- Model respons simulasi khusus bundle: konversi hanya bila kategori jangkar ikut dibeli (bundle_attach)
- Fase 1 ML: HistGradientBoostingClassifier per pasangan, peluang jangkar dan pelengkap dalam satu transaksi 14 hari tanpa offer, divalidasi out-of-time; target hanya bnd_ml.p_min-p_max; pasangan dengan AUC < min_auc kembali ke aturan
- Fase 2 ML: T-learner atas margin bersih uji bundle, gabungan semua pasangan; Fase 3 ML: Thompson sampling 5/10/15%; perpindahan fase dan penantang vs juara per pasangan otomatis

**Menunggu pihak luar**

- Integrasi App oleh vendor (spesifikasi docs/12)
- Aturan diskon bundle di POS

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §2.7
- Kesepakatan: Tahap 6

### SUP · Promo Dibiayai Supplier

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/sup-supplier` |
| Ukuran keberhasilan | Relevansi & kontribusi bersih setelah dana supplier |
| Kanal atau pemakai | In-app offer |
| Bergantung pada | PRM Personalized Promotion, EXP Mesin Eksperimen |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Promo supplier mana yang benar-benar relevan untuk pelanggan, bukan sekadar karena dibiayai?

Promo supplier per SKU: tiap member mendapat 1 SKU promo yang relevan, hanya bila margin PEPITO per SKU dan per member tetap aman setelah dana supplier, dan hanya bila offer internal pun akan lolos gate yang sama.

**Alur kerja**

1. **SKU**: SKU milik supplier dari master item; margin per SKU setelah diskon dan dana.
2. **Member**: SKU promo yang biasa dibeli, atau pengganti bila margin PEPITO tidak turun.
3. **Gate**: Model peluang beli: yang pasti dan yang mustahil tidak ditawari.
4. **Uji**: Kontribusi seluruh keranjang; kanibalisasi ikut terhitung.

**Data yang dibutuhkan**

- Data pendanaan supplier
- Afinitas member
- Margin

**Keluaran**

- Offer supplier yang lolos gate
- Laporan kinerja per supplier

**Sudah dibangun**

- Promo supplier dibaca dari config/supplier_config.json (supplier.promos) dengan porsi pendanaan
- Gate relevansi dan aturan keputusan sama dengan offer internal; margin dan batas atas memakai porsi diskon yang ditanggung PEPITO
- Kolom supplier, supplier_promo_id, funded_share di payload; langkah supplier di run harian dan NBA
- Laporan kinerja per supplier: promo diuji/belum, keputusan, kontribusi bersih per member, dan dana supplier maksimum (hp supplier-report)
- Promo level SKU: daftar SKU atau supplier_code (core.dim_item.supplier_code), diskon, dana Rp/unit (funding_rp_per_unit, per SKU atau seragam) atau porsi diskon (funded_share); promo level kategori ditolak
- Gate margin per SKU dari harga dan WAC: SKU di bawah margin floor setelah dana dikeluarkan, dengan dana tambahan yang dibutuhkan agar lolos di tabel kandidat
- Gate perpindahan per member: SKU pengganti hanya ditawarkan bila margin PEPITO per unit tidak lebih rendah dari SKU yang biasa dibeli member
- Fase 1 ML: HistGradientBoostingClassifier per promo, peluang beli SKU promo 14 hari tanpa offer, zona sup_ml.p_min-p_max; Fase 2 ML: T-learner atas margin bersih seluruh keranjang; tanpa bandit karena diskon ditetapkan supplier
- Tambahan penjualan SKU supplier vs kontrol (agregat, dengan CI) di evaluasi dan laporan supplier

**Menunggu pihak luar**

- Data pendanaan supplier per promo per SKU (saat ini belum tercatat di sistem; input lewat config)

**Pemicu untuk mulai:** Data pendanaan supplier per promo tersedia dan dapat dihubungkan ke SKU.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Kesepakatan: relevance gate untuk promo supplier, mencegah konflik kepentingan

### AVR · Pemulihan Stok

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/avr-availability` |
| Ukuran keberhasilan | Margin bersih yang terselamatkan vs kontrol |
| Kanal atau pemakai | In-app offer |
| Bergantung pada | SBS Rekomendasi Substitusi, PRM Personalized Promotion, EXP Mesin Eksperimen |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Saat SKU favorit pelanggan kosong di toko langganannya, apa yang menyelamatkan belanjanya?

Member yang SKU favoritnya sedang kosong ditawari 1 SKU pengganti yang tersedia dan aman marginnya, sebagai eksperimen terkontrol. Tidur bila data stok basi atau member berisiko terlalu sedikit.

**Alur kerja**

1. **Kosong**: SKU favorit kosong di awal hari di toko langganan.
2. **Pengganti**: Pengganti dari SBS yang tersedia di toko itu dan aman marginnya.
3. **Uji**: Diskon terkecil yang lolos uji detektabilitas; kontrol terkontrol.

**Data yang dibutuhkan**

- Stok harian per toko-SKU (core.fact_inventory_daily)
- SKU favorit member
- Pasangan pengganti (SBS)
- Margin per SKU

**Keluaran**

- Voucher pengganti per member
- Ringkasan favorit kosong dan pengganti

**Sudah dibangun**

- Stok bertanggal X dibaca sebagai stok awal hari X (tutup hari X-1), sesuai pemeriksaan data: 78,5% penjualan cocok dengan perubahan stok bila digeser satu hari
- Favorit: 3 SKU teratas per member yang dibeli minimal availability.min_fav_days hari dalam 180 hari
- Pengganti: pasangan SBS dengan bonus merek sama, harus tersedia di toko langganan dan lolos margin floor setelah diskon; satu voucher per member
- Tidur bila data stok lebih tua dari availability.max_stock_age_days hari atau member dengan pengganti kurang dari availability.min_at_risk
- Kolom anchor_sku (favorit yang kosong) di mapping dan payload; masuk antrean NBA dan buku besar nilai
- Toko dengan lebih dari availability.max_store_out_share SKU kosong dianggap data tidak wajar (mis. toko tidak aktif) dan dikecualikan

**Menunggu pihak luar**

- Pemberitahuan saat stok kembali dan arahan ke toko lain butuh kanal pesan ke member

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Blueprint Master Architecture: AVR Availability & Demand Recovery
- Pemeriksaan data stok 8 Des 2026: 34% pasangan member-favorit kosong minimal 1 hari dalam 28 hari

### TCH · Optimasi Waktu & Kanal

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/tch-timing-channel` |
| Ukuran keberhasilan | Engagement tanpa kenaikan opt-out |
| Kanal atau pemakai | Semua kanal berizin |
| Bergantung pada | EXL Exposure & Funnel, CPL Contact Policy & Slot Eksperimen |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Kapan dan melalui kanal apa sebuah pesan paling mungkin berguna tanpa membuat pelanggan jenuh?

Memilih waktu dan kanal berdasarkan respons, izin, dan frequency cap.

**Alur kerja**

1. **Pola**: Waktu respons per member.
2. **Kanal**: Sesuai izin dan biaya.
3. **Uji**: Jadwal personal vs tetap.

**Data yang dibutuhkan**

- Exposure log yang matang
- Preferensi kanal & consent
- Pola waktu kunjungan

**Keluaran**

- Waktu dan kanal per member

**Sudah dibangun**

- Jadwal personal dari kebiasaan belanja: perkiraan kunjungan berikutnya dan jam favorit
- Kanal push bila push aktif dan token perangkat valid, selain itu in-app
- Uji jadwal personal vs tetap di dalam kelompok penerima (HMAC per eksperimen), dibandingkan dari tingkat penukaran; tidak mengganggu estimand utama eksperimen
- Kolom timing_arm, send_date, send_hour, channel di payload dan instruksi App di paket tindakan
- Biaya dan batas push per periode per kanal (governance timing_channel.channels); member di atas batas dialihkan ke in-app, biaya kanal di finance__channel_cost.json
- Model respons simulasi untuk waktu kirim: jadwal personal menaikkan peluang voucher dilihat (personal_timing_view_boost)

**Menunggu pihak luar**

- Event exposure per jam dan kanal dari App

**Pemicu untuk mulai:** Exposure log telah berjalan dan lebih dari satu kanal berizin tersedia.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §2.5
- Kesepakatan: Tahap 6, butuh exposure log yang matang
