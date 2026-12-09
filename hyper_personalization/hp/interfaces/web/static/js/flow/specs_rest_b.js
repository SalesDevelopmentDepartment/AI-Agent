import { IN } from "./common.js";

const FEAT = { icon: "spark", name: "Fitur untuk semua mesin" };

export const REST_B = {
  c360: {
    decides: "Satu identitas dan profil terpadu untuk setiap member, dengan pseudonim untuk semua keluaran.",
    cadence: "Sinkron harian", outcome: "Coverage identitas atas penjualan",
    inputs: [{ icon: "users", name: "Master member DBWH" }, IN.sales, { icon: "phone", name: "Status aktivasi app" }],
    steps: [
      { kind: "data", title: "Sinkron member", what: "Master member dari DBWH disalin harian ke dim_member di PostgreSQL.", rules: ["Run harian terjadwal", "Berhenti dengan alert bila sumber kosong"], example: "26.512 member app tersinkron pagi ini." },
      { kind: "rule", title: "Resolusi identitas", what: "Kartu dan nomor HP dinormalisasi ke satu kunci sehingga satu orang tidak terhitung dua kali.", rules: ["Format nomor HP diseragamkan", "Kartu ganda digabung ke satu member"], example: "2 kartu lama dan 1 nomor HP → satu member." },
      { kind: "rule", title: "Toko langganan", what: "Toko langganan dihitung dari kunjungan. Bila tokonya sudah tidak aktif, dipindah ke toko aktif yang paling sering dikunjungi 90 hari terakhir.", rules: ["dim_store.is_active", "90 hari terakhir"], example: "Toko 027 tutup → dipindah ke toko 006." },
      { kind: "gate", title: "Pseudonimisasi", what: "Semua keluaran memakai pseudonim HMAC. Nama dan nomor HP tidak keluar dari sistem.", rules: ["Kunci HMAC tidak pernah berubah", "UI hanya menampilkan agregat"], example: "Member → M-3F2A1C." },
      { kind: "output", title: "Profil terpadu", what: "Fitur per member dipakai semua mesin.", rules: [], example: "Profil: toko 006, app aktif, consent ya." },
    ],
    outputs: [{ icon: "db", name: "dim_member" }, { icon: "lock", name: "Peta identitas", note: "terpseudonimisasi" }, FEAT],
    sleeps: ["Sumber member terbaca kosong: run dibatalkan sebelum tabel dikosongkan"],
  },
  readiness: {
    decides: "Apakah data siklus ini cukup baik untuk dipakai mesin, atau mesin harus menahan diri.",
    cadence: "Setiap siklus, sebelum mesin bertindak", outcome: "Gate lolos atau gagal per siklus",
    inputs: [IN.sales, { icon: "users", name: "Coverage identitas" }, { icon: "layers", name: "HPP & imputasi" }],
    steps: [
      { kind: "data", title: "Ukur kualitas", what: "Mesin mengukur porsi penjualan yang punya identitas member, porsi HPP yang diimputasi, dan kelengkapan hari terakhir.", rules: ["Per toko dan per hari"], example: "Coverage identitas 41%, HPP imputasi 6%." },
      { kind: "gate", title: "Coverage identitas", what: "Penjualan yang bisa dikaitkan ke member harus cukup besar agar efek bisa diukur.", rules: ["Minimal 30% penjualan"], example: "41% ≥ 30%. Lolos.", stop: "Mesin menahan peluncuran." },
      { kind: "gate", title: "Imputasi HPP", what: "Margin yang terlalu banyak ditebak membuat hitungan nilai tidak bisa dipercaya.", rules: ["HPP diimputasi maksimal 10%"], example: "6% ≤ 10%. Lolos.", stop: "Mesin menahan peluncuran." },
      { kind: "data", title: "Corong audiens", what: "Berapa member yang benar-benar bisa dijangkau: consent, app aktif, push opt-in.", rules: ["Dilaporkan per siklus"], example: "26.512 → 8.921 consent & app aktif." },
      { kind: "output", title: "Status gate", what: "Hasilnya menentukan apakah mesin aksi boleh bertindak siklus ini.", rules: [], example: "Gate: lolos." },
    ],
    outputs: [{ icon: "flag", name: "Status gate", note: "lolos / tahan" }, { icon: "users", name: "Corong audiens" }],
    sleeps: [],
  },
  segmentation: {
    decides: "Segmen setiap member berdasarkan seberapa baru, sering, dan besar belanjanya, sebagai dasar strata eksperimen.",
    cadence: "Setiap siklus", outcome: "Stabilitas dan daya pembeda segmen",
    inputs: [IN.sales, { icon: "layers", name: "Belanja per kategori" }],
    steps: [
      { kind: "data", title: "Skor RFM", what: "Setiap member diberi skor kuintil untuk recency, frequency, dan monetary.", rules: ["Kuintil 1–5", "Termasuk segmen At Risk"], example: "R5 F4 M3: Setia." },
      { kind: "model", title: "K-Means pembanding", what: "Clustering dijalankan sebagai penantang RFM.", rules: ["Hanya dipakai bila lebih stabil dan terpisah"], example: "5 klaster, keterpisahan sedikit lebih rendah." },
      { kind: "gate", title: "Uji stabilitas", what: "Segmen yang berganti-ganti antarperiode tidak berguna untuk eksperimen.", rules: ["Stabilitas 28 hari", "Keterpisahan segmen"], example: "RFM lebih stabil: RFM dipakai.", stop: "Penantang ditolak, RFM tetap dipakai." },
      { kind: "output", title: "Segmen & strata", what: "Dipakai sebagai strata undian dan dasar tabel efek per segmen.", rules: [], example: "Strata eksperimen: 5 segmen." },
    ],
    outputs: [{ icon: "users", name: "Segmen per member" }, { icon: "grid", name: "Strata eksperimen" }],
    sleeps: [],
  },
  affinity: {
    decides: "Seberapa suka member pada setiap kategori, dan produk mana yang saling melengkapi atau saling mengganti.",
    cadence: "Setiap siklus", outcome: "Lift asosiasi dan akurasi backtest",
    inputs: [IN.sales, { icon: "layers", name: "Hierarki produk" }],
    steps: [
      { kind: "data", title: "Afinitas kategori", what: "Porsi belanja setiap member per kategori, dihaluskan agar member dengan sedikit transaksi tidak ekstrem.", rules: ["365 hari", "Shrinkage ke pola populasi"], example: "Kopi 18% dari belanja member ini." },
      { kind: "model", title: "Asosiasi keranjang", what: "Produk yang sering muncul bersama dalam satu keranjang dicatat sebagai pelengkap.", rules: ["Lift keranjang", "SKU pelengkap per pasangan kategori"], example: "Kopi → gula: lift 1,8." },
      { kind: "rule", title: "Pisahkan pelengkap & pengganti", what: "Dibeli bersama = pelengkap. Dibeli member yang sama tapi jarang bersamaan = pengganti.", rules: [], example: "Kopi merek A ↔ merek B: pengganti." },
      { kind: "output", title: "Bahan mesin aksi", what: "Afinitas untuk targeting PRM, pasangan untuk CMP/BND, pengganti untuk SBS.", rules: [], example: "PRM membidik pecinta kopi." },
    ],
    outputs: [{ icon: "target", name: "Afinitas kategori", note: "per member" }, { icon: "layers", name: "Pasangan pelengkap & pengganti" }],
    sleeps: [],
  },
  timing: {
    decides: "Jarak beli khas setiap member per kategori dan seberapa lewat jadwalnya sekarang.",
    cadence: "Setiap siklus", outcome: "Akurasi prediksi tanggal beli berikutnya",
    inputs: [IN.sales],
    steps: [
      { kind: "data", title: "Median interval", what: "Jarak antar pembelian per member per kategori.", rules: [], example: "Kopi: 12, 11, 14, 12 hari → median 12." },
      { kind: "model", title: "Shrinkage hierarkis", what: "Bila data member sedikit, intervalnya ditarik ke pola kategori.", rules: ["k = 3"], example: "Member baru: 20 → 15 hari setelah ditarik." },
      { kind: "gate", title: "Backtest", what: "Prediksi tanggal beli berikutnya dibandingkan median mentah, median populasi, dan survival Kaplan-Meier.", rules: ["hp backtest-timing"], example: "Shrinkage paling akurat." },
      { kind: "output", title: "Bobot jatuh tempo", what: "Rasio keterlambatan menjadi bobot targeting mesin aksi.", rules: ["Tidak diklaim sebagai stok di rumah pelanggan"], example: "Rasio 1,7× → bobot penuh." },
    ],
    outputs: [{ icon: "clock", name: "Interval & rasio keterlambatan" }, FEAT],
    sleeps: [],
  },
  churn: {
    decides: "Member yang frekuensinya turun dibanding pola dirinya sendiri, dan perkiraan nilainya ke depan.",
    cadence: "Setiap siklus", outcome: "Presisi deteksi dan kalibrasi CLV",
    inputs: [IN.sales, { icon: "users", name: "Segmen RFM" }],
    steps: [
      { kind: "model", title: "Deteksi penurunan", what: "Frekuensi 90 hari terakhir dibandingkan dengan 275 hari sebelumnya untuk member yang sama.", rules: ["Uji Poisson", "Relatif ke pola sendiri"], example: "Dari 3× sebulan menjadi 1×: signifikan." },
      { kind: "model", title: "Nilai 90 hari", what: "Perkiraan nilai dan peluang masih aktif. BG/NBD + Gamma-Gamma dibandingkan dengan pembanding naif.", rules: ["Model terbaik dipilih otomatis lewat backtest"], example: "Nilai 90 hari ±Rp640 rb, peluang aktif 0,71." },
      { kind: "gate", title: "Backtest", what: "Model yang tidak mengalahkan pembanding naif tidak dipakai.", rules: ["hp clv"], example: "BG/NBD menang tipis." },
      { kind: "output", title: "Prioritas retensi", what: "Masukan untuk WBK dan laporan nilai member yang menurun.", rules: [], example: "Member masuk daftar prioritas WBK." },
    ],
    outputs: [{ icon: "alert", name: "Skor risiko tidak aktif" }, { icon: "wallet", name: "Nilai 90 hari" }],
    sleeps: [],
  },
  propensity: {
    decides: "Peluang member membeli kategori tertentu dalam 28 hari. Peluang beli bukan dampak promosi, jadi tidak memutuskan diskon.",
    cadence: "Setiap siklus", outcome: "AUC dan kalibrasi pada validasi berbasis waktu",
    inputs: [{ icon: "spark", name: "Fitur point-in-time", note: "per member-kategori" }],
    steps: [
      { kind: "data", title: "Label & fitur", what: "Fitur diambil per titik waktu agar tidak bocor dari masa depan.", rules: ["Horizon 28 hari"], example: "Fitur per 1 Nov, label: beli kopi 1–28 Nov?" },
      { kind: "model", title: "Regresi logistik", what: "Model peluang beli dilatih dan diuji pada periode setelahnya.", rules: ["Backtest berbasis waktu"], example: "Peluang beli kopi: 0,64." },
      { kind: "rule", title: "Kalibrasi Platt", what: "Peluang dikalibrasi per kategori agar angka 0,6 benar-benar berarti 60%.", rules: ["Brier mentah vs kalibrasi"], example: "0,64 → 0,58 setelah kalibrasi." },
      { kind: "gate", title: "Harus mengalahkan skor mesin", what: "Model dipakai hanya bila lebih baik dari afinitas × interval.", rules: [], example: "AUC 0,71 vs 0,66.", stop: "Kalah: skor afinitas × interval tetap dipakai." },
      { kind: "output", title: "Peluang beli", what: "Opsional: member dengan peluang sangat tinggi dikeluarkan dari promosi karena akan beli tanpa voucher.", rules: ["propensity_exclusion (saat ini nonaktif), ambang 0,9"], example: "Tidak dikeluarkan: 0,58 < 0,9." },
    ],
    outputs: [{ icon: "target", name: "Peluang beli", note: "per member-kategori" }],
    sleeps: ["Tidak dipakai bila tidak mengalahkan skor afinitas × interval"],
  },
  uplift: {
    decides: "Perkiraan efek tambahan per member per aksi, hanya dari data eksperimen acak.",
    cadence: "Setelah eksperimen selesai", outcome: "Qini dibanding tabel efek per segmen",
    inputs: [{ icon: "scale", name: "Assignment & outcome eksperimen" }, { icon: "spark", name: "Fitur pra-perlakuan" }],
    steps: [
      { kind: "data", title: "Hanya data acak", what: "Model dilatih hanya dari eksperimen acak agar efek yang dipelajari benar-benar sebab-akibat.", rules: ["Semua mesin aksi"], example: "4 eksperimen selesai, 9.800 member." },
      { kind: "model", title: "T-learner", what: "Dua model: hasil bila diberi dan bila tidak. Selisihnya adalah efek per member.", rules: [], example: "Efek PRM untuk member ini: +Rp6.100." },
      { kind: "gate", title: "Harus mengalahkan tabel segmen", what: "Dibandingkan dengan tabel efek per segmen memakai koefisien Qini pada data uji.", rules: ["hp learn-policy"], example: "Qini 0,031 vs 0,027.", stop: "Kalah: tabel efek per segmen tetap dipakai." },
      { kind: "output", title: "Efek per member", what: "Dipakai orkestrasi bila terbukti lebih baik.", rules: [], example: "Tabel efek per member per aksi." },
    ],
    outputs: [{ icon: "scale", name: "Efek per member per aksi" }],
    sleeps: ["Menunggu cukup data acak dari pilot live"],
  },
};
