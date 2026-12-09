import { IN } from "./common.js";

const PAYLOAD = { icon: "send", name: "Payload mesin", note: "voucher, BIA, pengingat" };

export const REST_C = {
  app: {
    decides: "Penawaran dan rekomendasi yang tayang di App, beserta catatan apakah sampai, dilihat, dan ditukar.",
    cadence: "Setiap siklus", outcome: "Tingkat terkirim dan dilihat",
    inputs: [PAYLOAD, { icon: "phone", name: "Token perangkat", note: "push opt-in" }],
    steps: [
      { kind: "data", title: "Tulis paket", what: "Mesin menulis paket per siklus: voucher, Buy It Again, waktu dan kanal kirim.", rules: ["Format sesuai spesifikasi integrasi App (docs/12)"], example: "Paket 8 Des: 1.784 voucher, 6.000 daftar BIA." },
      { kind: "rule", title: "Aturan tayang", what: "Vendor App menayangkan sesuai jadwal dan aturan penukaran.", rules: ["Tiga tingkat integrasi", "Uji penerimaan sebelum live"], example: "Voucher tampil Kamis 17.00." },
      { kind: "data", title: "Impor event", what: "Event terkirim dan dilihat dari App diimpor ke tabel exposure.", rules: ["Validasi format", "Kunci idempoten: aman diimpor ulang"], example: "1.702 delivered, 1.109 viewed." },
      { kind: "output", title: "Exposure tercatat", what: "Dipakai modul EXL untuk funnel dan validitas eksperimen.", rules: [], example: "ml_stg.hp_offer_exposure terisi." },
    ],
    outputs: [{ icon: "phone", name: "Tayangan di App" }, { icon: "history", name: "Exposure", note: "delivered, viewed" }],
    sleeps: ["Integrasi App oleh vendor belum aktif"],
  },
  journey: {
    decides: "Urutan kategori di beranda App untuk setiap member, dan shopping list personal.",
    cadence: "Setiap siklus", outcome: "NDCG@5 dibanding urutan populer",
    inputs: [IN.sales, { icon: "target", name: "Afinitas & discovery" }],
    steps: [
      { kind: "data", title: "Porsi belanja terbaru", what: "Belanja per kategori dengan peluruhan, sehingga kebiasaan terbaru lebih berat.", rules: ["Half-life 60 hari", "180 hari"], example: "Roti, susu, kopi di atas." },
      { kind: "rule", title: "Tambah discovery", what: "Kategori yang mungkin disukai tapi belum dibeli diberi sedikit bobot.", rules: ["Bobot discovery 0,3"], example: "Buah naik ke posisi 4." },
      { kind: "gate", title: "Backtest NDCG", what: "Urutan personal diuji terhadap transaksi 28 hari berikutnya, dibanding urutan populer.", rules: ["NDCG@5", "hp backtest-journey"], example: "0,61 vs 0,44." },
      { kind: "output", title: "Urutan beranda", what: "Lima kategori teratas per member dan shopping list dari Buy It Again.", rules: ["k = 5"], example: "Roti, Susu, Kopi, Buah, Telur." },
    ],
    outputs: [{ icon: "grid", name: "Urutan kategori", note: "per member" }, { icon: "layers", name: "Shopping list" }],
    sleeps: ["Event digital per sesi belum tercatat"],
  },
  instore: {
    decides: "Voucher aktif yang bisa dipakai member di kasir atau dicetak di struk digital.",
    cadence: "Setiap siklus", outcome: "Penukaran di toko",
    inputs: [PAYLOAD, { icon: "store", name: "Konteks toko" }],
    steps: [
      { kind: "data", title: "Kumpulkan voucher aktif", what: "Voucher aktif dari semua mesin digabung per member.", rules: ["Hanya yang masih berlaku"], example: "Member punya 1 voucher roti aktif." },
      { kind: "rule", title: "Pesan struk", what: "Pesan disusun dalam bahasa Indonesia sesuai jenis penawaran.", rules: ["Voucher, poin, pengingat, bundle, semua kategori"], example: "\"Roti tawar favoritmu diskon 5% sampai 22 Des.\"" },
      { kind: "gate", title: "Izin & integrasi POS", what: "File hanya dipakai bila integrasi POS disetujui IT dan tidak mengganggu kasir.", rules: ["Atas izin member"], example: "Menunggu persetujuan IT.", stop: "File disiapkan, belum dipakai kasir." },
      { kind: "output", title: "File POS", what: "File voucher per member untuk POS dan struk digital.", rules: ["hp pos-offers"], example: "pos_offers.csv siap." },
    ],
    outputs: [{ icon: "store", name: "Voucher di POS" }, { icon: "brief", name: "Pesan struk digital" }],
    sleeps: ["Integrasi POS belum disetujui IT"],
  },
  service: {
    decides: "Konteks minimum tentang pelanggan untuk staf layanan, dan tema keluhan yang perlu ditinjau manusia.",
    cadence: "Saat dibutuhkan dan harian", outcome: "Waktu penyelesaian dan kepuasan",
    inputs: [{ icon: "users", name: "Profil terbatas", note: "sesuai izin" }, { icon: "brief", name: "Feedback pelanggan" }],
    steps: [
      { kind: "gate", title: "Data minimum", what: "Kartu staf hanya berisi yang perlu: frekuensi, kunjungan terakhir, tiga kategori favorit, voucher aktif.", rules: ["Tanpa nomor HP dan alamat"], example: "Datang 2× seminggu, favorit roti, susu, kopi." },
      { kind: "model", title: "Klasifikasi feedback", what: "LLM lokal mengklasifikasi tema dan sentimen. Bila server tidak terjangkau, dipakai aturan kata kunci.", rules: ["Ollama qwen3:14b di server internal", "Data tidak keluar ke layanan luar"], example: "\"Roti basi\" → keamanan pangan, negatif." },
      { kind: "gate", title: "Antrean review", what: "Feedback penting selalu ditinjau manusia.", rules: ["Keamanan pangan, keselamatan, uang/poin, reputasi, keluhan berulang", "LLM berbeda dengan aturan"], example: "Masuk antrean review." },
      { kind: "output", title: "Konteks & tema", what: "Kartu staf dan ringkasan tema untuk tim layanan.", rules: [], example: "service__review_queue.csv." },
    ],
    outputs: [{ icon: "users", name: "Kartu konteks staf" }, { icon: "flag", name: "Antrean review" }],
    sleeps: ["Kanal layanan dan aturan akses belum disepakati"],
  },
  assistant: {
    decides: "Jawaban percakapan dan shopping list dari bahasa natural. Harga, stok, dan rekomendasi tetap dihitung sistem, bukan LLM.",
    cadence: "Saat ditanya", outcome: "Akurasi jawaban dan keamanan",
    inputs: [{ icon: "layers", name: "Produk aktif 12 bulan" }, { icon: "wallet", name: "Harga rata-rata 90 hari" }, PAYLOAD],
    steps: [
      { kind: "model", title: "Pahami pertanyaan", what: "LLM lokal menafsirkan kebutuhan dan mencari produk secara semantik.", rules: ["qwen3:14b + bge-m3, di server internal", "ID dan data pribadi member tidak dikirim ke LLM"], example: "\"Bahan sarapan sehat\" → roti gandum, susu, buah." },
      { kind: "data", title: "Ambil fakta sistem", what: "Jawaban hanya disusun dari fakta: produk aktif, Buy It Again, voucher aktif, harga rata-rata.", rules: [], example: "Roti gandum Rp18 rb, voucher 5% aktif." },
      { kind: "gate", title: "Cek keterbumian", what: "Setiap produk dan harga di jawaban harus ada di fakta. Bila tidak, dipakai jawaban templat.", rules: ["Evaluasi berkala (hp assistant-eval)"], example: "Semua produk ada di fakta. Lolos.", stop: "Jawaban LLM dibuang, templat dipakai." },
      { kind: "output", title: "Jawaban & daftar", what: "Shopping list dan penjelasan rekomendasi.", rules: ["Cadangan tanpa LLM bila server mati"], example: "Daftar 4 produk + 1 voucher." },
    ],
    outputs: [{ icon: "brief", name: "Jawaban terverifikasi" }, { icon: "layers", name: "Shopping list" }],
    sleeps: ["Server LLM tidak terjangkau: aturan kata kunci dan templat"],
  },
  merch_insight: {
    decides: "Perubahan perilaku belanja yang signifikan per kategori dan segmen, untuk tim Merchandising.",
    cadence: "Setiap Senin", outcome: "Akurasi sinyal dan adopsi tim",
    inputs: [IN.sales, { icon: "users", name: "Segmen RFM" }],
    steps: [
      { kind: "data", title: "Agregasi mingguan", what: "Penetrasi kategori dan belanja per pembeli, per divisi dan segmen.", rules: ["4 minggu vs 12 minggu"], example: "Penetrasi buah 4 minggu: 21%, 12 minggu: 26%." },
      { kind: "gate", title: "Uji perubahan", what: "Hanya perubahan yang signifikan secara statistik yang dilaporkan.", rules: ["Uji antar minggu"], example: "Penurunan buah signifikan." },
      { kind: "rule", title: "Rinci penyebab", what: "Perubahan dipecah per divisi dan segmen pelanggan.", rules: [], example: "Turun terutama di segmen Menurun." },
      { kind: "output", title: "Kirim insight", what: "Dikirim rutin lewat kanal alert dari run harian.", rules: ["Outbox, webhook, email"], example: "Ringkasan Senin terkirim." },
    ],
    outputs: [{ icon: "brief", name: "Insight mingguan" }, { icon: "alert", name: "Peringatan perubahan" }],
    sleeps: [],
  },
  store_ops: {
    decides: "Rencana stok per toko untuk SKU yang diuji, dan pola pelanggan serta ketersediaan favorit per toko.",
    cadence: "Setiap peluncuran dan harian", outcome: "Stockout pada SKU yang diuji",
    inputs: [{ icon: "users", name: "Penerima offer per toko" }, IN.stock],
    steps: [
      { kind: "data", title: "Proyeksi permintaan", what: "Dari jumlah penerima offer per toko, mesin memproyeksikan tambahan permintaan SKU uji.", rules: [], example: "Toko 003: 62 penerima voucher roti." },
      { kind: "rule", title: "Kebutuhan stok", what: "Tambahan stok per SKU per toko masuk paket tindakan promosi.", rules: [], example: "Roti tawar +18 pcs di toko 003." },
      { kind: "gate", title: "Data stok wajar?", what: "Toko dengan lebih dari 50% SKU tercatat kosong ditandai sebagai data tidak wajar.", rules: [], example: "Toko 027 ditandai." },
      { kind: "output", title: "Laporan toko", what: "Pola pelanggan, peluang lokal, dan favorit member yang kosong per toko.", rules: ["store_ops__favorite_availability.csv"], example: "Toko 006: 4% favorit kosong, 112 member terdampak." },
    ],
    outputs: [{ icon: "store", name: "Rencana stok per toko" }, { icon: "users", name: "Pola pelanggan per toko" }],
    sleeps: [],
  },
  demand: {
    decides: "Perkiraan permintaan 4 minggu per kategori dan toko, serta permintaan yang tertahan karena stok kosong.",
    cadence: "Mingguan", outcome: "WAPE dibanding metode saat ini",
    inputs: [IN.sales, IN.stock, { icon: "send", name: "Rencana aksi mesin" }],
    steps: [
      { kind: "data", title: "Agregasi", what: "Unit per kategori × toko × minggu, termasuk efek libur.", rules: ["Ramadan, menjelang Lebaran, Lebaran, akhir tahun"], example: "Kopi toko 003: 420 unit/minggu." },
      { kind: "model", title: "Empat metode", what: "Minggu sama tahun lalu, rata-rata 4 minggu, regresi lag, dan gradient boosting.", rules: [], example: "Gradient boosting: 438 unit." },
      { kind: "gate", title: "Pilih lewat backtest", what: "Metode dengan WAPE terkecil dalam 8 minggu terakhir dipilih otomatis.", rules: ["Backtest 8 minggu"], example: "Gradient boosting WAPE 14% terbaik." },
      { kind: "data", title: "Permintaan tertahan", what: "SKU kosong di awal hari yang biasanya laku dihitung nilai per hari.", rules: ["Terjual dalam 28 hari terakhir"], example: "Susu UHT toko 006: ±Rp410 rb/hari tertahan." },
      { kind: "output", title: "Sinyal Purchasing", what: "Forecast 4 minggu dan 50 SKU terlaris.", rules: [], example: "purchasing__sku_demand_forecast.csv." },
    ],
    outputs: [{ icon: "layers", name: "Forecast 4 minggu" }, { icon: "alert", name: "Permintaan tertahan" }],
    sleeps: ["Tim Purchasing belum memakai sinyal"],
  },
  economics: {
    decides: "Nilai tambah bersih seluruh program untuk manajemen, tanpa hitung ganda.",
    cadence: "Setiap siklus evaluasi", outcome: "Kontribusi tambahan total",
    inputs: [{ icon: "scale", name: "Evaluasi semua mesin" }, { icon: "users", name: "Global holdout" }, { icon: "wallet", name: "CLV & biaya program" }],
    steps: [
      { kind: "data", title: "Kumpulkan hasil", what: "Hasil evaluasi semua eksperimen dan kebijakan produksi, termasuk yang sudah dihentikan.", rules: [], example: "6 kebijakan produksi, 2 dihentikan." },
      { kind: "rule", title: "Produksi vs holdout", what: "Klaim total memakai global holdout gabungan, sehingga tidak ada hitung ganda antarmesin.", rules: ["Batas bawah CI untuk business case", "Tumpang tindih dilaporkan"], example: "Total +Rp38 jt, jumlah per mesin +Rp41 jt." },
      { kind: "rule", title: "Tingkat bukti", what: "Nilai dipisah: proyeksi eksperimen, terukur di produksi, run-rate tahunan, tervalidasi Finance.", rules: ["config/finance_validation.json"], example: "Run-rate Rp1,2 M/tahun, belum divalidasi." },
      { kind: "output", title: "Net Value Created", what: "Run-rate dikurangi biaya program.", rules: ["ledger.program_cost_rp_per_year"], example: "Buku besar nilai di halaman Platform." },
    ],
    outputs: [{ icon: "wallet", name: "Buku besar nilai" }, { icon: "brief", name: "Ringkasan eksekutif" }],
    sleeps: [],
  },
};
