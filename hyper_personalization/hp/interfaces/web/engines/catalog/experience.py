from __future__ import annotations

from hp.interfaces.web.engines.catalog.builder import module

L = "experience"

MODULES = [
    module(
        "app", "APP", "Aktivasi In-App", L, 2, "partial",
        question="Apakah keputusan mesin benar-benar sampai ke layar pelanggan, dan bisakah kita membuktikannya?",
        summary="Kanal aktivasi pertama: App menayangkan offer dan Buy It Again, lalu mencatat setiap exposure.",
        metric="Delivery & view rate", channel="Loyalty app",
        inputs=["Paket payload dari mesin", "Token perangkat dan push opt-in"],
        outputs=["Offer dan rekomendasi tayang", "Exposure ke offer_exposure"],
        flow=[("Payload", "Ditulis mesin per siklus."), ("Tayang", "App menampilkan sesuai jadwal."), ("Catat", "Assigned, delivered, viewed, redeemed.")],
        source=["Dokumen §3 tahap 6, §6.1 lapisan aktivasi, §11.1 activation", "Kesepakatan: integrasi App teruji sebelum Tahap 3"],
        built=["Payload voucher dan Buy It Again per member", "Instruksi pencatatan exposure untuk tim App",
               "Spesifikasi integrasi untuk vendor aplikasi (docs/12_spesifikasi_integrasi_app.md): tiga tingkat, "
               "format file voucher dan event, aturan tampilan dan penukaran, uji penerimaan",
               "Impor file event App (delivered/viewed) ke ml_stg.hp_offer_exposure dengan validasi dan kunci idempoten (hp import-app-events)"],
        pending=[],
        blocked=[
                 "Integrasi App oleh vendor (spesifikasi docs/12)"],
        deps=["promotion", "bia"],
    ),
    module(
        "journey", "JRN", "Shopping Journey Personal", L, 6, "partial",
        question="Bagaimana homepage, kategori, pencarian, dan shopping list menyesuaikan diri dengan setiap pelanggan?",
        summary="Personalisasi tampilan dan urutan konten di App atau e-commerce, termasuk pencarian semantik dan shopping list.",
        metric="Conversion & revenue per sesi", channel="App / e-commerce",
        inputs=["Event digital (view, search, add-to-cart)", "Afinitas", "Stok"],
        outputs=["Urutan konten per pelanggan", "Shopping list personal"],
        flow=[("Kandidat", "Dari recommender dan afinitas."), ("Ranking", "Learning to rank, NDCG@K."), ("Uji", "A/B tampilan personal vs umum.")],
        source=["Dokumen §2.4, §5.2 learning to rank, §5.4 NLP & embeddings"],
        built=["Urutan kategori beranda per member: porsi belanja terbaru (half-life) + skor discovery (hp journey)",
               "Backtest NDCG@K urutan personal vs populer dari transaksi 28 hari berikutnya (hp backtest-journey)",
               "Shopping list memakai Buy It Again yang sudah ada"],
        trigger="Event digital per sesi tercatat dan aksi rekomendasi Tahap 4 terbukti bernilai.",
        pending=[],
        blocked=[
                 "Event sesi App (view, search, add-to-cart)",
                 "Uji A/B tampilan di App"],
        deps=["affinity", "app"],
    ),
    module(
        "instore", "STR", "Personalisasi di Toko & POS", L, 6, "partial",
        question="Bagaimana penawaran personal hadir saat pelanggan berbelanja di toko fisik?",
        summary="Menghubungkan loyalty app, POS, dan digital receipt dengan penawaran berbasis konteks toko, berbasis izin.",
        metric="Redemption di toko & kontribusi", channel="POS / digital receipt",
        inputs=["Identifikasi member di kasir", "Offer aktif", "Konteks toko"],
        outputs=["Offer di POS atau struk digital"],
        flow=[("Identifikasi", "Member dikenali di kasir atas izin."), ("Offer", "Dari keputusan mesin."), ("Catat", "Exposure dan redemption.")],
        built=[
               "File voucher aktif per member dari semua mesin untuk POS dan struk digital (hp pos-offers)",
               "Pesan struk dalam bahasa Indonesia sesuai jenis penawaran (voucher, poin, pengingat, bundle, semua kategori)"],
        source=["Dokumen §2.8", "Kesepakatan: POS read-only saat ini, integrasi POS tidak boleh diremehkan"],
        trigger="Integrasi POS untuk menulis offer disetujui IT dan tidak mengganggu operasi kasir.",
        pending=[],
        blocked=[
                 "Integrasi POS untuk menampilkan dan mencatat penawaran di kasir"],
        deps=["app", "contact"],
    ),
    module(
        "service", "SRV", "Customer-Aware Service", L, 6, "partial",
        question="Apa yang perlu diketahui staf layanan tentang pelanggan ini agar dapat membantu lebih baik?",
        summary="Ringkasan preferensi dan riwayat yang diizinkan untuk staf, serta klasifikasi feedback pelanggan.",
        metric="Waktu penyelesaian & kepuasan", channel="Customer service",
        inputs=["Profil terbatas sesuai izin", "Feedback pelanggan"],
        outputs=["Konteks pelanggan untuk staf", "Tema dan isu dari feedback"],
        flow=[("Konteks", "Data minimum yang diizinkan."), ("Feedback", "Klasifikasi tema dan sentimen."), ("Review", "Manusia untuk kasus penting.")],
        built=[
               "Kartu konteks staf dengan data minimum: frekuensi, kunjungan terakhir, tiga kategori favorit, voucher aktif (hp staff-card)",
               "Klasifikasi tema dan sentimen feedback dengan LLM lokal (Ollama qwen3:14b), cadangan aturan kata kunci bila server tidak terjangkau atau jawaban tidak valid (hp classify-feedback)",
               "Antrean review untuk feedback penting: keamanan pangan, keselamatan, uang/poin, reputasi, keluhan berulang, dan klasifikasi LLM yang berbeda dari aturan (service__review_queue.csv)"],
        source=["Dokumen §2.9, §5.6 memahami feedback pelanggan"],
        trigger="Kanal layanan dan aturan akses data minimum disepakati.",
        pending=[],
        blocked=[
                 "Kanal layanan dan aturan akses data minimum",
                 "Sumber feedback pelanggan yang rutin"],
        deps=["c360", "privacy"],
    ),
    module(
        "assistant", "AST", "Asisten Belanja (LLM)", L, 6, "partial",
        question="Bisakah pelanggan meminta kebutuhan belanjanya dalam bahasa sehari-hari dan mendapat jawaban yang benar?",
        summary="LLM sebagai antarmuka percakapan dan penjelasan. Prediksi, harga, dan stok tetap dihitung mesin dan sistem internal.",
        metric="Akurasi jawaban & keamanan", channel="App",
        inputs=["Recommender dan optimizer internal", "Harga dan stok tervalidasi", "API berizin"],
        outputs=["Shopping list dari bahasa natural", "Penjelasan rekomendasi"],
        flow=[("Pahami", "LLM menafsirkan kebutuhan."), ("Hitung", "Recommender dan optimizer menyusun jawaban."), ("Validasi", "Harga, stok, izin.")],
        built=["Asisten berbasis LLM lokal di server internal (Ollama qwen3:14b untuk memahami dan merangkai, bge-m3 "
               "untuk pencarian semantik produk); tanpa layanan berbayar",
               "Jawaban hanya dari fakta sistem: pencarian produk aktif 12 bulan, Buy It Again, voucher aktif, harga "
               "rata-rata 90 hari dari transaksi",
               "Cadangan tanpa LLM (aturan kata kunci dan jawaban templat) bila server tidak terjangkau",
               "ID dan data pribadi member tidak dikirim ke LLM; indeks embedding disimpan di cache (hp ask)",
               "Pemeriksaan keterbumian setiap jawaban LLM (produk dan harga harus ada di fakta, jika tidak memakai templat) dan evaluasi berkala (hp assistant-eval)"],
        source=["Dokumen §5.4, §5.6, §11.3", "Kesepakatan: LLM paling akhir, hanya antarmuka, dengan jalur eskalasi hardware"],
        trigger="Produk, harga, stok, API izin, dan pengalaman digital stabil, serta kapasitas komputasi internal tersedia.",
        pending=[],
        blocked=[
                 "Nama produk dari core.dim_item (product_name_column)",
                 "Stok real-time dan API izin",
                 "Antarmuka percakapan di App"],
        deps=["journey", "privacy"],
    ),
]
