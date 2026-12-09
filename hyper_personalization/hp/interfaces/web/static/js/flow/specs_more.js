import { IN } from "./common.js";

const shared = { kind: "gate", title: "Gerbang fitur bersama",
  what: "Sinyal ini hanya dipakai mesin lain bila terbukti membuat prediksi lebih akurat. Jika tidak, mesin tetap memakai fitur dasarnya.",
  rules: ["Kenaikan AUC minimal 0,005", "Batas bawah selang kepercayaan kenaikan > 0", "Brier score tidak memburuk"],
  stop: "Sinyal tidak dipakai, mesin aksi tetap berjalan dengan fitur dasar." };

export const MORE = {
  preference: {
    decides: "Preferensi personal tiap member: merek, harga, ukuran kemasan, dan SKU yang paling mungkin dipilih.",
    cadence: "Dihitung ulang setiap siklus", outcome: "Akurasi pilihan SKU dan kenaikan AUC mesin aksi",
    inputs: [IN.sales, IN.product],
    steps: [
      { kind: "data", title: "Riwayat pilihan", what: "Setiap pembelian dicatat sebagai pilihan di antara SKU sekategori.", rules: ["365 hari terakhir", "Kemasan dikenali bila cakupan data ≥ 80%"], example: "Member memilih roti merek A 9 dari 11 kali." },
      { kind: "model", title: "Profil preferensi", what: "Kecenderungan merek, rentang harga, dan ukuran kemasan per member.", rules: ["Kesetiaan merek", "Posisi harga relatif kategori", "Ukuran kemasan khas"], example: "Setia merek A, harga menengah, kemasan 400 g." },
      { kind: "model", title: "Pilihan SKU", what: "Untuk tiap kategori, SKU yang paling mungkin dibeli member dalam 28 hari.", rules: ["20% penantang diundi HMAC", "Diadopsi bila terbukti lebih baik"], example: "SKU: roti tawar gandum merek A 400 g." },
      shared,
      { kind: "output", title: "Dipakai mesin aksi", what: "Fitur preferensi dan pilihan SKU dipakai PRM, CMP, LOY, dan lainnya.", rules: ["Tidak pernah memutuskan sendiri"], example: "PRM memakai SKU pilihan PPI untuk voucher roti." },
    ],
    outputs: [{ icon: "spark", name: "Fitur preferensi", note: "merek, harga, kemasan" }, { icon: "target", name: "SKU pilihan", note: "per member per kategori" }],
    sleeps: ["Kenaikan akurasi tidak terbukti"],
  },
  wallet: {
    decides: "Perkiraan porsi dompet belanja member yang belum kita tangkap, per kategori.",
    cadence: "Dihitung ulang setiap siklus", outcome: "Ketepatan memilih kategori celah",
    inputs: [IN.sales, IN.product],
    steps: [
      { kind: "data", title: "Belanja per kategori", what: "Belanja setiap member dipetakan per kategori selama setahun.", rules: ["Minimal 3 hari belanja", "365 hari"], example: "Member belanja Rp1,2 jt/bulan, 0 di buah." },
      { kind: "model", title: "Member serupa", what: "Setiap member dibandingkan dengan 50 member paling mirip untuk memperkirakan dompet penuhnya.", rules: ["50 tetangga terdekat", "Ruang 20 dimensi"], example: "Member serupa menghabiskan 8% dompet untuk buah." },
      { kind: "rule", title: "Celah kategori", what: "Selisih antara perkiraan dompet dan belanja aktual menjadi celah.", rules: ["Celah minimal 10% dompet kategori", "Kategori dengan minimal 200 member"], example: "Celah buah: ±Rp96 rb/bulan." },
      shared,
      { kind: "output", title: "Dipakai mesin aksi", what: "Celah dipakai CMP sebagai penantang pemilihan kategori.", rules: ["Penantang 20% di CMP"], example: "CMP menawarkan buah ke sebagian member." },
    ],
    outputs: [{ icon: "wallet", name: "Porsi dompet", note: "per member" }, { icon: "target", name: "Kategori celah", note: "urutan per member" }],
    sleeps: ["Kurang dari 200 member per kategori"],
  },
  lifecycle: {
    decides: "Tahap hidup setiap member: baru, tumbuh, setia, menurun, atau hilang.",
    cadence: "Dihitung ulang setiap siklus", outcome: "Efek treatment per tahap dan routing kebijakan",
    inputs: [IN.sales, IN.member],
    steps: [
      { kind: "data", title: "Pola 90 hari", what: "Frekuensi dan nilai belanja 90 hari terakhir dibanding sebelumnya.", rules: ["Jendela 90 hari", "Member < 90 hari dianggap baru"], example: "90 hari terakhir: 10 kunjungan, sebelumnya 14." },
      { kind: "rule", title: "Klasifikasi tahap", what: "Aturan rasio menentukan tahap member.", rules: ["Tumbuh: rasio ≥ 1,2", "Menurun: rasio ≤ 0,7 atau lewat jadwal ≥ 1,5×", "Hilang: lewat jadwal ≥ 3× dan ≥ 60 hari"], example: "Rasio 0,71, lewat jadwal 1,2×: Setia (hampir menurun)." },
      shared,
      { kind: "gate", title: "Routing per tahap", what: "Jika kebijakan per tahap terbukti lebih baik daripada per segmen RFM, NBA memakai tahap.", rules: ["Batas bawah IPS > kebijakan saat ini", "dan > kebijakan RFM"], example: "Belum terbukti: NBA tetap per RFM." },
      { kind: "output", title: "Tahap & efek per tahap", what: "Tahap dipakai sebagai fitur dan dasar pelaporan efek.", rules: [], example: "Laporan: efek PRM di tahap Menurun +4%." },
    ],
    outputs: [{ icon: "users", name: "Tahap member", note: "5 tahap" }, { icon: "scale", name: "Efek per tahap", note: "dari eksperimen" }],
    sleeps: ["Routing tidak terbukti lebih baik"],
  },
  mission: {
    decides: "Misi belanja di balik setiap kunjungan, misalnya isi ulang cepat atau belanja besar.",
    cadence: "Dihitung ulang setiap siklus", outcome: "Kenaikan akurasi mesin aksi",
    inputs: [IN.sales, IN.product],
    steps: [
      { kind: "data", title: "Komposisi kunjungan", what: "Setiap struk diringkas: kategori, nilai, jumlah barang, jam, akhir pekan.", rules: ["180 hari", "Minimal 2.000 kunjungan"], example: "Struk: 4 barang, Rp68 rb, jam 07.40, hari kerja." },
      { kind: "model", title: "Kelompokkan misi", what: "KMeans mengelompokkan kunjungan menjadi 3–6 misi, lalu menamainya otomatis.", rules: ["Dilatih sekali pada 20.000 sampel", "8 dimensi komposisi"], example: "Kunjungan ini: Isi ulang cepat." },
      shared,
      { kind: "output", title: "Profil misi member", what: "Porsi misi per member menjadi fitur mesin aksi.", rules: [], example: "Member ini 70% isi ulang cepat." },
    ],
    outputs: [{ icon: "target", name: "Misi per kunjungan" }, { icon: "spark", name: "Profil misi member" }],
    sleeps: ["Kurang dari 2.000 kunjungan"],
  },
  contact: {
    decides: "Siapa yang boleh dihubungi, oleh mesin mana, dan di slot eksperimen mana.",
    cadence: "Setiap siklus, sebelum undian", outcome: "Opt-out tidak naik dan eksperimen tidak tercemar",
    inputs: [{ icon: "layers", name: "Kandidat dari 7 mesin" }, IN.contact, IN.member],
    steps: [
      { kind: "gate", title: "Consent", what: "Tanpa izin marketing aktif, member tidak boleh dihubungi.", rules: ["Consent marketing", "App aktif"], example: "Consent aktif." },
      { kind: "gate", title: "Kunci eksperimen", what: "Member yang sedang di eksperimen aktif (kedua kelompok) tidak disentuh mesin lain.", rules: ["Slot eksperimen: 1 per member", "Penerima offer yang masih berlaku tidak masuk eksperimen baru"], example: "Tidak sedang di eksperimen." },
      { kind: "gate", title: "Batas frekuensi", what: "Diterapkan sebelum undian agar eksperimen tetap tidak bias.", rules: ["Maksimal 2 penawaran per 28 hari", "Satu aksi utama pada satu waktu"], example: "1 pesan dalam 28 hari: masih boleh 1 lagi." },
      { kind: "gate", title: "Arbitrase PRM vs WBK", what: "Irisan member 30–60 hari dibagi tegas ke salah satu mesin.", rules: ["Lewat jadwal ≥ 1,5× → WBK"], example: "Rasio 1,2× → PRM." },
      { kind: "output", title: "Daftar boleh dihubungi", what: "Hasilnya dipakai NBA untuk alokasi akhir.", rules: [], example: "Member boleh dihubungi oleh PRM." },
    ],
    outputs: [{ icon: "users", name: "Daftar boleh dihubungi" }, { icon: "lock", name: "Slot eksperimen" }],
    sleeps: [],
  },
  nba: {
    decides: "Satu aksi utama untuk setiap member pada periode ini, termasuk keputusan tidak memberi apa-apa.",
    cadence: "Setiap siklus", outcome: "Nilai kebijakan dibanding aksi tunggal terbaik",
    inputs: [{ icon: "layers", name: "Kandidat dari 7 mesin" }, { icon: "scale", name: "Tabel efek", note: "segmen × aksi" }, IN.contact],
    steps: [
      { kind: "data", title: "Kumpulkan kandidat", what: "Setiap mesin aksi mengusulkan member dan penawarannya.", rules: ["Termasuk pilihan tanpa aksi"], example: "PRM, CMP, dan LOY mengusulkan member ini." },
      { kind: "gate", title: "Contact policy", what: "Consent, kunci eksperimen, batas frekuensi, arbitrase.", rules: ["Lihat modul CPL"], example: "Lolos." },
      { kind: "rule", title: "Mode alokasi", what: "Antrean sesuai daya uji (default), berbasis nilai (NBO), atau adaptif (Thompson).", rules: ["Antrean: tiap mesin ambil secukupnya × 1,2", "NBO aktif bila ≥ 2 mesin punya bukti per segmen"], example: "Mode antrean: PRM mengambil member ini." },
      { kind: "random", title: "Eksplorasi", what: "Sebagian keputusan diacak dengan probabilitas tercatat agar kebijakan bisa dievaluasi.", rules: ["20% eksplorasi saat NBO aktif", "Propensitas dicatat per member"], example: "Tidak terkena eksplorasi." },
      { kind: "output", title: "Satu aksi utama", what: "Keputusan akhir dan propensitasnya dicatat untuk evaluasi off-policy.", rules: ["Tanpa aksi bila semua nilai ≤ 0"], example: "Voucher roti 5% dari PRM." },
    ],
    outputs: [{ icon: "send", name: "Satu aksi per member" }, { icon: "history", name: "Propensitas tercatat" }],
    sleeps: ["NBO tidur sampai ada bukti dari ≥ 2 mesin"],
  },
};
