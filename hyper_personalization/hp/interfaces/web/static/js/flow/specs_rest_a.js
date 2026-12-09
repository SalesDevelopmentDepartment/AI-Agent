import { IN } from "./common.js";

const APP = { icon: "phone", name: "Paket App", note: "dibaca vendor aplikasi" };

export const REST_A = {
  bia: {
    decides: "Daftar produk yang paling mungkin dibeli ulang setiap member pada kunjungan berikutnya.",
    cadence: "Setiap siklus, backtest ulang tiap 28 hari", outcome: "Hit rate dibanding rekomendasi populer",
    inputs: [IN.sales, IN.stock, { icon: "clock", name: "Interval pembelian", note: "per member per SKU" }],
    steps: [
      { kind: "data", title: "Kandidat beli ulang", what: "Mesin mengambil SKU yang pernah dibeli berulang oleh member dalam setahun terakhir.", rules: ["Hanya SKU yang dibeli lebih dari sekali", "Riwayat 365 hari"], example: "Member membeli susu UHT 14 kali dan roti tawar 11 kali." },
      { kind: "rule", title: "Urutkan dengan peluruhan", what: "Pembelian terbaru diberi bobot lebih besar. Lama peluruhan (half-life) dipilih lewat backtest, bukan ditebak.", rules: ["Half-life dipilih di periode tuning", "Diuji di periode sesudahnya"], example: "Susu UHT di urutan 1 karena dibeli 4 hari lalu." },
      { kind: "gate", title: "Backtest vs populer", what: "Setiap 28 hari mesin menguji ulang: apakah daftar personal menebak pembelian berikutnya lebih baik daripada daftar produk terlaris?", rules: ["8 titik potong dua mingguan", "Selang kepercayaan dengan SE per member"], example: "Hit rate personal 31% vs populer 9%.", stop: "Bila kalah, half-life lama tetap dipakai dan hasilnya dilaporkan." },
      { kind: "random", title: "Holdout Buy It Again", what: "Sebagian member sengaja tidak diberi daftar agar nilai daftar ini bisa diukur.", rules: ["10% member (bia_holdout_share)", "Undian HMAC, stabil antarsiklus"], example: "Member ini masuk kelompok yang diberi daftar." },
      { kind: "output", title: "Tampil di App", what: "Daftar dikirim ke paket App dan tampil sama untuk semua kelompok eksperimen, sehingga tidak mencemari pengukuran promosi.", rules: ["Sama untuk treatment dan kontrol promosi"], example: "Beranda App: Susu UHT, Roti tawar, Telur." },
    ],
    outputs: [{ icon: "layers", name: "Daftar Buy It Again", note: "per member" }, APP, { icon: "scale", name: "Kelompok holdout", note: "10%, tidak diberi daftar" }],
    sleeps: ["Integrasi App oleh vendor belum aktif (daftar disiapkan, belum tayang)"],
  },
  replenishment: {
    decides: "Pengingat tanpa diskon untuk member yang produk rutinnya hampir jatuh tempo. Sekarang berjalan sebagai langkah pertama PRM.",
    cadence: "Bagian dari siklus PRM", outcome: "Pembelian ulang tambahan tanpa biaya diskon",
    inputs: [IN.sales, IN.stock, { icon: "clock", name: "Interval beli", note: "per member-kategori" }],
    steps: [
      { kind: "data", title: "Jarak beli khas", what: "Jarak beli setiap member per kategori dihitung dan dihaluskan bila datanya sedikit.", rules: ["Shrinkage hierarkis", "Minimal 4 hari beli setahun"], example: "Kopi dibeli rata-rata tiap 12 hari." },
      { kind: "gate", title: "Jendela jatuh tempo", what: "Hanya member yang berada di sekitar jadwal belinya yang diingatkan, tidak terlalu awal, tidak terlambat.", rules: ["0,7–1,5× jarak beli biasanya", "Skor = afinitas × bobot jatuh tempo"], example: "Sudah 11 hari: rasio 0,92, masuk jendela.", stop: "Di luar jendela: tidak diingatkan siklus ini." },
      { kind: "gate", title: "Cek stok toko utama", what: "SKU rutin dicek ketersediaannya di toko langganan member.", rules: ["routine_sku_in_stock harus ya"], example: "Kopi bubuk 200 g ada di toko 003.", stop: "SKU kosong: pengingat tidak dikirim." },
      { kind: "rule", title: "Pilih waktu & kanal", what: "Waktu dan kanal kirim dipilih dari kebiasaan belanja (TCH).", rules: ["Push bila aktif dan token valid, selain itu in-app", "Tanpa diskon, biaya nol"], example: "Push Kamis jam 08.00." },
      { kind: "output", title: "Pengingat terkirim", what: "Nilainya diukur sebagai satu pembelian tambahan tanpa biaya diskon, dikali porsi yang terdorong.", rules: ["Eksposur diskon nol"], example: "Pengingat kopi terkirim." },
    ],
    outputs: [{ icon: "send", name: "Daftar pengingat", note: "per member" }, { icon: "store", name: "Rencana stok SKU rutin" }],
    sleeps: ["Dipensiunkan sebagai mesin terpisah (retired_programs); berjalan di dalam PRM"],
  },
  substitute: {
    decides: "Tiga alternatif pengganti untuk SKU favorit setiap member, dipakai saat favorit habis.",
    cadence: "Setiap siklus", outcome: "Penjualan yang terselamatkan saat stok kosong",
    inputs: [IN.sales, IN.stock, { icon: "layers", name: "Preferensi merek" }],
    steps: [
      { kind: "data", title: "Pasangan pengganti", what: "Dua SKU dianggap saling mengganti bila sering dibeli bergantian oleh member yang sama, tapi jarang dalam satu keranjang.", rules: ["365 hari", "Minimal 5 member membeli keduanya"], example: "Susu UHT merek A ↔ merek A rasa lain." },
      { kind: "rule", title: "Bobot merek sama", what: "Pengganti dari merek yang sama diprioritaskan karena lebih mungkin diterima.", rules: ["same_brand_boost 0,5", "Diuji di backtest"], example: "Merek sama naik ke urutan pertama." },
      { kind: "gate", title: "Buang yang kosong", what: "Pengganti yang stoknya juga habis tidak direkomendasikan.", rules: ["Stok awal hari X dari snapshot bertanggal X", "Cocok 78,5% dengan penjualan"], example: "Pengganti ke-2 kosong, diganti urutan ke-4." },
      { kind: "gate", title: "Backtest ketepatan", what: "Saat member benar-benar pindah SKU, apakah pilihannya ada di daftar pengganti? Dibanding SKU terlaris kategori.", rules: ["hp backtest-substitute"], example: "Tepat 42% vs terlaris 17%." },
      { kind: "output", title: "Daftar pengganti", what: "Dipakai mesin AVR untuk penawaran saat favorit kosong.", rules: ["Nama SKU dan nama pengganti disertakan"], example: "3 pengganti untuk susu UHT." },
    ],
    outputs: [{ icon: "layers", name: "Alternatif per SKU per member" }, { icon: "send", name: "Bahan untuk AVR" }],
    sleeps: ["Data stok tidak tersedia: daftar tetap dibuat tanpa saringan stok"],
  },
  timing_channel: {
    decides: "Kapan dan lewat kanal apa setiap pesan dikirim, tanpa membuat member jenuh.",
    cadence: "Setiap payload", outcome: "Tingkat dilihat dan ditukar tanpa kenaikan opt-out",
    inputs: [IN.sales, IN.member, { icon: "phone", name: "Token perangkat", note: "push opt-in" }],
    steps: [
      { kind: "data", title: "Pola kunjungan", what: "Dari 180 hari terakhir, mesin memperkirakan kunjungan berikutnya dan jam favorit member.", rules: ["Lookback 180 hari", "Kirim 1 hari sebelum perkiraan kunjungan"], example: "Biasa datang Jumat sore, jam 17–18." },
      { kind: "random", title: "Jadwal personal vs tetap", what: "Di dalam kelompok penerima, separuh dikirim sesuai jadwal personal dan separuh di jam tetap, agar efek waktu bisa diukur.", rules: ["personal_share 50%", "Jam tetap 09.00", "Tidak mengganggu estimand eksperimen utama"], example: "Member ini dapat jadwal personal: Kamis 17.00." },
      { kind: "gate", title: "Pilih kanal", what: "Push dipakai bila aktif dan token valid; selain itu in-app.", rules: ["Push maksimal 4 per 28 hari", "Di atas batas dialihkan ke in-app"], example: "Push sudah 2 kali bulan ini: masih boleh." },
      { kind: "output", title: "Payload bertanggal", what: "Kolom waktu dan kanal ditulis ke payload untuk App.", rules: ["timing_arm, send_date, send_hour, channel"], example: "send_date 11 Des, send_hour 17, push." },
    ],
    outputs: [{ icon: "clock", name: "Waktu kirim", note: "per member" }, { icon: "phone", name: "Kanal", note: "push / in-app" }],
    sleeps: ["Event exposure per jam dan kanal dari App belum tersedia (efek diukur dari penukaran)"],
  },
  bandit: {
    decides: "Porsi alokasi setiap mesin aksi yang bergeser pelan ke yang terbukti lebih baik, sambil tetap belajar.",
    cadence: "Setiap siklus (mode adaptive)", outcome: "Regret dibanding kebijakan tetap",
    inputs: [{ icon: "history", name: "Log keputusan", note: "dengan propensitas" }, { icon: "scale", name: "Outcome eksperimen" }],
    steps: [
      { kind: "data", title: "Prior dari eksperimen", what: "Setiap mesin dimulai dari hasil eksperimen yang sudah selesai: berapa nilai bersihnya dan seberapa yakin.", rules: ["Minimal 30 member per kelompok"], example: "PRM: +Rp4.200 per member, CI lebar." },
      { kind: "random", title: "Thompson sampling", what: "Mesin mengambil sampel dari keyakinan tiap mesin. Yang sering menang sampel mendapat porsi lebih besar.", rules: ["Diulang tiap siklus", "Propensitas dicatat untuk evaluasi"], example: "Sampel siklus ini: AVR tertinggi." },
      { kind: "gate", title: "Batas perubahan", what: "Porsi tidak boleh melompat terlalu jauh dalam satu siklus, dan setiap mesin tetap punya porsi minimum.", rules: ["Porsi minimum 5%", "Langkah perubahan maksimal 25%"], example: "AVR naik dari 10% ke 12,5%, bukan ke 40%." },
      { kind: "output", title: "Bobot alokasi baru", what: "Bobot dipakai NBA bila governance nba.mode = adaptive.", rules: [], example: "PRM 24%, WBK 19%, CMP 16%, AVR 12,5%." },
    ],
    outputs: [{ icon: "sliders", name: "Bobot alokasi adaptif" }, { icon: "history", name: "Propensitas tercatat" }],
    sleeps: ["Menunggu hasil eksperimen nyata setelah pilot live", "Hanya aktif bila nba.mode = adaptive"],
  },
  offer_opt: {
    decides: "Besar diskon per segmen yang memaksimalkan nilai bersih tanpa melewati plafon anggaran.",
    cadence: "Setiap siklus", outcome: "Nilai teralokasi dibanding heuristik",
    inputs: [{ icon: "scale", name: "Efek per segmen × diskon" }, { icon: "wallet", name: "Plafon anggaran" }, IN.product],
    steps: [
      { kind: "data", title: "Nilai per pilihan", what: "Untuk setiap segmen, mesin menghitung nilai bersih dan biaya dari setiap tingkat diskon.", rules: ["Diskon 5%, 10%, 15%", "Termasuk pilihan tanpa diskon"], example: "Segmen Setia: 5% → +Rp3.900, 10% → +Rp4.100." },
      { kind: "rule", title: "Knapsack pilihan ganda", what: "Satu tingkat diskon dipilih per segmen sehingga total nilai maksimal dan total biaya di bawah plafon.", rules: ["Margin setelah diskon ≥ 5%", "Plafon liabilitas diskon per siklus"], example: "Plafon Rp25 jt: Setia 5%, Menurun 10%." },
      { kind: "gate", title: "Bandingkan heuristik", what: "Solusi optimasi hanya dipakai bila nilainya mengalahkan aturan sederhana (diskon terkecil yang layak).", rules: ["Dilaporkan berdampingan"], example: "Optimasi +6% lebih bernilai.", stop: "Kalah: heuristik tetap dipakai." },
      { kind: "output", title: "Alokasi diskon", what: "Tingkat diskon per segmen diteruskan ke mesin aksi.", rules: [], example: "Tabel diskon per segmen." },
    ],
    outputs: [{ icon: "sliders", name: "Diskon per segmen" }, { icon: "flag", name: "Perbandingan vs heuristik" }],
    sleeps: ["Menunggu efek per aksi yang andal dari pilot live"],
  },
};
