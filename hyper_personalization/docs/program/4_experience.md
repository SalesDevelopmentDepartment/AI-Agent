# 4. Pengalaman Pelanggan

> Dokumen ini dihasilkan dari katalog modul (`hp/interfaces/web/engines/catalog/`) dan `config/team.json`. Jangan diubah langsung: ubah katalog, lalu jalankan `uv run hp docs`.

Titik sentuh tempat keputusan mesin sampai ke pelanggan dan exposure-nya tercatat.

Rujukan dokumen strategi: Dokumen §2.4, §2.8, §2.9, §6. Jumlah modul: 5.

[Kembali ke ringkasan program](README.md)

### APP · Aktivasi In-App

| | |
|---|---|
| Tahap | 2 · Data nyata & shadow |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/app-app` |
| Ukuran keberhasilan | Delivery & view rate |
| Kanal atau pemakai | Loyalty app |
| Bergantung pada | PRM Personalized Promotion, BIA Buy It Again |
| Dipakai oleh | JRN Shopping Journey Personal, STR Personalisasi di Toko & POS, EXL Exposure & Funnel |

**Pertanyaan bisnis:** Apakah keputusan mesin benar-benar sampai ke layar pelanggan, dan bisakah kita membuktikannya?

Kanal aktivasi pertama: App menayangkan offer dan Buy It Again, lalu mencatat setiap exposure.

**Alur kerja**

1. **Payload**: Ditulis mesin per siklus.
2. **Tayang**: App menampilkan sesuai jadwal.
3. **Catat**: Assigned, delivered, viewed, redeemed.

**Data yang dibutuhkan**

- Paket payload dari mesin
- Token perangkat dan push opt-in

**Keluaran**

- Offer dan rekomendasi tayang
- Exposure ke offer_exposure

**Sudah dibangun**

- Payload voucher dan Buy It Again per member
- Instruksi pencatatan exposure untuk tim App
- Spesifikasi integrasi untuk vendor aplikasi (docs/12_spesifikasi_integrasi_app.md): tiga tingkat, format file voucher dan event, aturan tampilan dan penukaran, uji penerimaan
- Impor file event App (delivered/viewed) ke ml_stg.hp_offer_exposure dengan validasi dan kunci idempoten (hp import-app-events)

**Menunggu pihak luar**

- Integrasi App oleh vendor (spesifikasi docs/12)

**Kriteria selesai Tahap 2:** Gate lolos, baseline mengalahkan pembandingnya, shadow berjalan beberapa minggu tanpa error atau pelanggaran governance, integrasi App teruji.

**Dasar kesepakatan**

- Dokumen §3 tahap 6, §6.1 lapisan aktivasi, §11.1 activation
- Kesepakatan: integrasi App teruji sebelum Tahap 3

### JRN · Shopping Journey Personal

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/jrn-journey` |
| Ukuran keberhasilan | Conversion & revenue per sesi |
| Kanal atau pemakai | App / e-commerce |
| Bergantung pada | AFF Afinitas & Asosiasi Produk, APP Aktivasi In-App |
| Dipakai oleh | AST Asisten Belanja (LLM) |

**Pertanyaan bisnis:** Bagaimana homepage, kategori, pencarian, dan shopping list menyesuaikan diri dengan setiap pelanggan?

Personalisasi tampilan dan urutan konten di App atau e-commerce, termasuk pencarian semantik dan shopping list.

**Alur kerja**

1. **Kandidat**: Dari recommender dan afinitas.
2. **Ranking**: Learning to rank, NDCG@K.
3. **Uji**: A/B tampilan personal vs umum.

**Data yang dibutuhkan**

- Event digital (view, search, add-to-cart)
- Afinitas
- Stok

**Keluaran**

- Urutan konten per pelanggan
- Shopping list personal

**Sudah dibangun**

- Urutan kategori beranda per member: porsi belanja terbaru (half-life) + skor discovery (hp journey)
- Backtest NDCG@K urutan personal vs populer dari transaksi 28 hari berikutnya (hp backtest-journey)
- Shopping list memakai Buy It Again yang sudah ada

**Menunggu pihak luar**

- Event sesi App (view, search, add-to-cart)
- Uji A/B tampilan di App

**Pemicu untuk mulai:** Event digital per sesi tercatat dan aksi rekomendasi Tahap 4 terbukti bernilai.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §2.4, §5.2 learning to rank, §5.4 NLP & embeddings

### STR · Personalisasi di Toko & POS

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/str-instore` |
| Ukuran keberhasilan | Redemption di toko & kontribusi |
| Kanal atau pemakai | POS / digital receipt |
| Bergantung pada | APP Aktivasi In-App, CPL Contact Policy & Slot Eksperimen |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Bagaimana penawaran personal hadir saat pelanggan berbelanja di toko fisik?

Menghubungkan loyalty app, POS, dan digital receipt dengan penawaran berbasis konteks toko, berbasis izin.

**Alur kerja**

1. **Identifikasi**: Member dikenali di kasir atas izin.
2. **Offer**: Dari keputusan mesin.
3. **Catat**: Exposure dan redemption.

**Data yang dibutuhkan**

- Identifikasi member di kasir
- Offer aktif
- Konteks toko

**Keluaran**

- Offer di POS atau struk digital

**Sudah dibangun**

- File voucher aktif per member dari semua mesin untuk POS dan struk digital (hp pos-offers)
- Pesan struk dalam bahasa Indonesia sesuai jenis penawaran (voucher, poin, pengingat, bundle, semua kategori)

**Menunggu pihak luar**

- Integrasi POS untuk menampilkan dan mencatat penawaran di kasir

**Pemicu untuk mulai:** Integrasi POS untuk menulis offer disetujui IT dan tidak mengganggu operasi kasir.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §2.8
- Kesepakatan: POS read-only saat ini, integrasi POS tidak boleh diremehkan

### SRV · Customer-Aware Service

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/srv-service` |
| Ukuran keberhasilan | Waktu penyelesaian & kepuasan |
| Kanal atau pemakai | Customer service |
| Bergantung pada | C36 Customer 360 & Identitas, PRV Privasi & Consent |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Apa yang perlu diketahui staf layanan tentang pelanggan ini agar dapat membantu lebih baik?

Ringkasan preferensi dan riwayat yang diizinkan untuk staf, serta klasifikasi feedback pelanggan.

**Alur kerja**

1. **Konteks**: Data minimum yang diizinkan.
2. **Feedback**: Klasifikasi tema dan sentimen.
3. **Review**: Manusia untuk kasus penting.

**Data yang dibutuhkan**

- Profil terbatas sesuai izin
- Feedback pelanggan

**Keluaran**

- Konteks pelanggan untuk staf
- Tema dan isu dari feedback

**Sudah dibangun**

- Kartu konteks staf dengan data minimum: frekuensi, kunjungan terakhir, tiga kategori favorit, voucher aktif (hp staff-card)
- Klasifikasi tema dan sentimen feedback dengan LLM lokal (Ollama qwen3:14b), cadangan aturan kata kunci bila server tidak terjangkau atau jawaban tidak valid (hp classify-feedback)
- Antrean review untuk feedback penting: keamanan pangan, keselamatan, uang/poin, reputasi, keluhan berulang, dan klasifikasi LLM yang berbeda dari aturan (service__review_queue.csv)

**Menunggu pihak luar**

- Kanal layanan dan aturan akses data minimum
- Sumber feedback pelanggan yang rutin

**Pemicu untuk mulai:** Kanal layanan dan aturan akses data minimum disepakati.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §2.9, §5.6 memahami feedback pelanggan

### AST · Asisten Belanja (LLM)

| | |
|---|---|
| Tahap | 6 · Perluasan |
| Status | Sudah dibangun |
| Penanggung jawab | Tristan Ramdhani |
| Branch | `modul/ast-assistant` |
| Ukuran keberhasilan | Akurasi jawaban & keamanan |
| Kanal atau pemakai | App |
| Bergantung pada | JRN Shopping Journey Personal, PRV Privasi & Consent |
| Dipakai oleh | tidak ada |

**Pertanyaan bisnis:** Bisakah pelanggan meminta kebutuhan belanjanya dalam bahasa sehari-hari dan mendapat jawaban yang benar?

LLM sebagai antarmuka percakapan dan penjelasan. Prediksi, harga, dan stok tetap dihitung mesin dan sistem internal.

**Alur kerja**

1. **Pahami**: LLM menafsirkan kebutuhan.
2. **Hitung**: Recommender dan optimizer menyusun jawaban.
3. **Validasi**: Harga, stok, izin.

**Data yang dibutuhkan**

- Recommender dan optimizer internal
- Harga dan stok tervalidasi
- API berizin

**Keluaran**

- Shopping list dari bahasa natural
- Penjelasan rekomendasi

**Sudah dibangun**

- Asisten berbasis LLM lokal di server internal (Ollama qwen3:14b untuk memahami dan merangkai, bge-m3 untuk pencarian semantik produk); tanpa layanan berbayar
- Jawaban hanya dari fakta sistem: pencarian produk aktif 12 bulan, Buy It Again, voucher aktif, harga rata-rata 90 hari dari transaksi
- Cadangan tanpa LLM (aturan kata kunci dan jawaban templat) bila server tidak terjangkau
- ID dan data pribadi member tidak dikirim ke LLM; indeks embedding disimpan di cache (hp ask)
- Pemeriksaan keterbumian setiap jawaban LLM (produk dan harga harus ada di fakta, jika tidak memakai templat) dan evaluasi berkala (hp assistant-eval)

**Menunggu pihak luar**

- Nama produk dari core.dim_item (product_name_column)
- Stok real-time dan API izin
- Antarmuka percakapan di App

**Pemicu untuk mulai:** Produk, harga, stok, API izin, dan pengalaman digital stabil, serta kapasitas komputasi internal tersedia.

**Kriteria selesai Tahap 6:** Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal.

**Dasar kesepakatan**

- Dokumen §5.4, §5.6, §11.3
- Kesepakatan: LLM paling akhir, hanya antarmuka, dengan jalur eskalasi hardware
