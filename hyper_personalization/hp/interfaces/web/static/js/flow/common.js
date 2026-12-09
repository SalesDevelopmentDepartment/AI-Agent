export const IN = {
  sales: { icon: "db", name: "Transaksi POS", note: "baris struk 365 hari terakhir" },
  member: { icon: "users", name: "Member & izin", note: "consent marketing, app aktif" },
  product: { icon: "layers", name: "Produk, harga, margin", note: "harga jual & HPP per SKU" },
  stock: { icon: "store", name: "Stok toko harian", note: "snapshot awal hari" },
  contact: { icon: "history", name: "Buku kontak", note: "pesan & eksperimen yang berjalan" },
  intel: { icon: "spark", name: "Sinyal intelijen", note: "PPI, SOW, LCO, MOM" },
};

export const OUT = {
  payload: (what) => ({ icon: "send", name: "Payload penawaran", note: what }),
  control: { icon: "scale", name: "Kelompok pembanding", note: "tidak diberi apa-apa, diukur" },
  verdict: { icon: "flag", name: "Rekomendasi", note: "luncurkan / tahan per kandidat" },
  log: { icon: "history", name: "Log keputusan", note: "propensitas & alasan tercatat" },
};

export const fresh = (example) => ({
  kind: "gate", title: "Cek kesegaran data",
  what: "Sebelum menghitung apa pun, mesin memastikan data transaksi dan stok cukup baru dan lengkap. Data yang basi bisa membuat keputusan salah, jadi mesin memilih tidur.",
  rules: ["Data terlambat maksimal 2 hari", "Volume transaksi harian minimal 50% dari biasanya", "Gagal salah satu: siklus dilewati, tidak ada voucher keluar"],
  example: example || "Data terakhir 7 Des, hari ini 8 Des: terlambat 1 hari, lolos.",
  stop: "Mesin tidur dan mencatat alasannya di Pemantauan.",
});

export const eligible = (extra, example, count = "eligible") => ({
  kind: "gate", title: "Saring member yang layak", count,
  what: "Hanya member yang mengizinkan dihubungi, aktif di app, dan punya riwayat belanja cukup yang boleh masuk. Ini menjaga privasi dan membuat hasil bisa diukur.",
  rules: ["Consent marketing aktif dan app aktif", "Minimal 4 transaksi dalam 365 hari", ...extra],
  example, stop: "Member tidak disentuh mesin ini pada siklus ini.",
});

export const power = (example, count = "target") => ({
  kind: "gate", title: "Uji ekonomi & daya uji", count,
  what: "Mesin menghitung apakah efek yang realistis bisa dibuktikan dengan jumlah member yang ada, dan apakah nilainya menutup biaya diskon. Kandidat yang mustahil dibuktikan tidak diluncurkan.",
  rules: ["Daya uji 80%, tingkat salah 5%, analisis 2 tahap", "Efek minimum yang bisa dideteksi harus masuk akal", "Margin setelah diskon minimal 5%", "Plafon liabilitas diskon per siklus"],
  example, stop: "Rekomendasi: tahan. Tidak ada voucher keluar untuk kandidat ini.",
});

export const draw = (example) => ({
  kind: "random", title: "Undian HMAC",
  what: "Member dibagi ke kelompok diberi dan pembanding dengan undian yang deterministik dari nomor rumah tangga. Hasilnya selalu sama bila diulang, sehingga bisa diaudit.",
  rules: ["10% member disisihkan sebagai holdout global", "Unit undian: rumah tangga, bukan kartu", "Kunci rahasia HMAC tidak pernah berubah"],
  example,
});

export const contact = (example) => ({
  kind: "gate", title: "Contact policy & orkestrasi",
  what: "Sebelum dikirim, keputusan dicocokkan dengan buku kontak lintas mesin agar member tidak dibanjiri pesan dan eksperimen tidak saling mencemari.",
  rules: ["Maksimal 2 penawaran per 28 hari", "Satu aksi utama per member pada satu waktu", "Member di eksperimen aktif tidak disentuh mesin lain", "Antrean mesin: PRM, WBK, CMP, BND, LOY, SUP, AVR"],
  example, stop: "Member dilewati siklus ini dan diberikan ke mesin berikutnya atau tidak diberi apa-apa.",
});

export const measure = (outcome, example) => ({
  kind: "output", title: "Kirim & ukur hasil",
  what: `Penawaran dikirim lewat app, lalu hasilnya dibandingkan dengan kelompok pembanding. ${outcome}`,
  rules: ["Jendela penawaran 14 hari", "Evaluasi dengan selang kepercayaan, bukan sekadar angka redeem", "Guardrail: opt-out, komplain, dan stok habis tidak boleh naik"],
  example,
});
