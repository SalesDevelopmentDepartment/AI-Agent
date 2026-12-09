export const STORES = [
  ["002", "Pepito Supermarket Tuban"], ["003", "Pepito Express Taman Griya"], ["005", "Pepito Market Uluwatu"],
  ["006", "Pepito Market Nusa Dua"], ["007", "Pepito Market Hayam Wuruk"], ["008", "Pepito Market Petitenget"],
  ["010", "Pepito Express Pecatu"],
];

export const PROGRAMS = {
  PRM: { name: "Promo Personal", status: "Bekerja", does: "Voucher hanya untuk member yang butuh dorongan untuk belanja." },
  WBK: { name: "Ajak Kembali", status: "Bekerja", does: "Menyapa member yang mulai jarang datang sebelum benar-benar hilang." },
  CMP: { name: "Produk Pelengkap", status: "Bekerja", does: "Menawarkan produk yang cocok dengan belanjaan rutin member." },
  BND: { name: "Paket Personal", status: "Sedang belajar", does: "Paket beberapa produk sesuai kebiasaan member." },
  LOY: { name: "Poin Loyalty", status: "Sedang belajar", does: "Poin sebagai ganti diskon untuk member yang tidak peka harga." },
  SUP: { name: "Promo Supplier", status: "Menunggu data", does: "Promo yang dibiayai supplier untuk member yang cocok." },
  AVR: { name: "Pengganti Stok Kosong", status: "Menunggu data", does: "Menawarkan pengganti saat produk favorit sedang kosong." },
};

export const STAGES = ["Baru", "Tumbuh", "Setia", "Menurun", "Hilang"];
const MISSIONS = ["Isi ulang cepat", "Belanja besar", "Belanja harian", "Fokus segar"];
const CATS = ["Roti", "Susu", "Kopi", "Buah", "Sayur", "Snack", "Minuman", "Daging", "Bumbu", "Deterjen", "Popok", "Beras", "Telur", "Mi instan"];
const PAIRS = [["Roti", "Selai"], ["Kopi", "Gula"], ["Mi instan", "Telur"], ["Beras", "Minyak goreng"], ["Susu", "Sereal"], ["Popok", "Tisu basah"], ["Snack", "Minuman"]];

function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const pick = (r, xs) => xs[Math.floor(r() * xs.length)];
const round = (v, step) => Math.round(v / step) * step;

function offer(r, prog, fav, gap, stage) {
  const pair = pick(r, PAIRS);
  const pct = pick(r, [5, 10, 10, 15]);
  if (prog === "PRM" && (stage === "Menurun" || stage === "Hilang")) return { text: `Voucher ${fav} ${pct}%`,
    why: "Kunjungan makin jarang dalam 2 bulan terakhir. Voucher kategori favorit untuk menahan sebelum pindah ke tempat lain." };
  if (prog === "PRM") return { text: `Voucher ${fav} ${pct}%`, why: pick(r, [
    `Belanja ${fav.toLowerCase()} turun 3 minggu terakhir. Voucher kecil biasanya cukup untuk member seperti ini.`,
    "Lebih sering datang saat ada promo. Tanpa dorongan, kunjungan berikutnya cenderung mundur.",
    "Keranjang mengecil dibanding bulan lalu. Voucher diarahkan ke kategori yang paling sering dibeli."]) };
  if (prog === "WBK") return { text: `Voucher kembali ${pct}%`, why: `Belum datang ${18 + Math.floor(r() * 30)} hari, padahal biasanya setiap ${3 + Math.floor(r() * 6)} hari.` };
  if (prog === "CMP") return { text: `Coba ${gap} ${pct}%`, why: `Rutin beli ${fav.toLowerCase()} di sini, tapi ${gap.toLowerCase()} dibeli di tempat lain.` };
  if (prog === "BND") return { text: `Paket ${pair[0]} + ${pair[1]}`, why: `Sering beli ${pair[0].toLowerCase()} dan ${pair[1].toLowerCase()} terpisah. Paket membuatnya lebih hemat.` };
  return { text: "Poin ganda minggu ini", why: "Tidak peka harga. Poin lebih bernilai bagi member ini daripada potongan harga." };
}

const SKIP = [
  "Tetap belanja rutin tanpa voucher. Diskon hanya akan memotong margin.",
  "Sudah menerima 2 pesan bulan ini. Batas kontak tercapai.",
  "Tidak ada program yang diperkirakan menambah nilai minggu ini.",
];
const DROP = {
  PRM: "Tetap beli tanpa voucher", WBK: "Masih datang rutin", CMP: "Belum ada produk pelengkap yang cocok",
  BND: "Masih tahap uji di toko ini", LOY: "Lebih peka harga daripada poin", SUP: "Belum ada dana supplier", AVR: "Data stok belum harian",
};

function member(r, i) {
  const store = pick(r, STORES);
  const stage = pick(r, [...STAGES, "Setia", "Setia", "Tumbuh"]);
  const fav = pick(r, CATS);
  const fav2 = pick(r, CATS.filter((c) => c !== fav));
  const gap = pick(r, CATS.filter((c) => c !== fav && c !== fav2));
  const visits = stage === "Hilang" ? 0.2 : stage === "Menurun" ? 0.6 : 1 + Math.floor(r() * 3);
  const basket = round(60000 + r() * 260000, 1000);
  const u = r();
  const decision = u < 0.1 ? "PEMBANDING" : u < 0.42 ? "TIDAK DIBERI" : "DIBERI";
  const progs = stage === "Menurun" || stage === "Hilang" ? ["WBK", "WBK", "PRM"] : ["PRM", "PRM", "CMP", "CMP", "BND", "LOY"];
  const prog = decision === "DIBERI" ? pick(r, progs) : null;
  const o = prog ? offer(r, prog, fav, gap, stage) : null;
  const used = decision === "DIBERI" && r() < 0.34;
  const lift = used ? round(basket * (0.25 + r() * 0.6), 500) : 0;
  const cost = used ? round(basket * 0.08, 500) : 0;
  const saved = decision === "TIDAK DIBERI" ? round(basket * 0.08, 500) : 0;
  const result = decision === "PEMBANDING" ? "Belanja seperti biasa" : decision === "TIDAK DIBERI"
    ? (r() < 0.8 ? "Tetap belanja" : "Belum belanja") : used ? "Dipakai" : "Belum dipakai";
  return {
    id: String(1002000000 + Math.floor(r() * 899999999)).replace(/(\d{4})(\d{3})(\d{3})/, "$1 $2 $3"),
    i, store: store[0], storeName: store[1], stage, mission: pick(r, MISSIONS), fav: [fav, fav2], gap,
    visits, basket, decision, prog, offer: o ? o.text : decision === "PEMBANDING" ? "Kelompok pembanding" : "Tidak diberi apa-apa",
    why: o ? o.why : decision === "PEMBANDING" ? "Diundi acak untuk tidak menerima apa pun, sebagai pembanding hasil program." : pick(r, SKIP),
    result, used, value: lift - cost, lift, cost, saved,
    seed: Math.floor(r() * 1e9),
  };
}

let cache = null;
export function members() {
  if (cache) return cache;
  const r = rng(20261208);
  cache = Array.from({ length: 2400 }, (_, i) => member(r, i));
  return cache;
}

export function candidates(m) {
  const r = rng(m.seed);
  const pool = Object.keys(PROGRAMS).filter((k) => k !== m.prog && PROGRAMS[k].status !== "Menunggu data").sort(() => r() - 0.5).slice(0, m.prog ? 2 : 3);
  const rows = pool.map((k) => ({ prog: k, value: round(-15000 + r() * 22000, 500), chosen: false, note: DROP[k] }));
  if (m.prog) rows.unshift({ prog: m.prog, value: round(8000 + r() * 30000, 500), chosen: true, note: "Nilai tertinggi untuk member ini" });
  return rows.map((x) => ({ ...x, name: PROGRAMS[x.prog].name }));
}

export function history(m) {
  const r = rng(m.seed + 7);
  const out = [];
  const d = new Date(2026, 10, 30);
  for (let w = 0; w < 8; w++) {
    const day = new Date(d.getTime() - w * 7 * 86400000);
    const label = day.toLocaleDateString("id-ID", { day: "numeric", month: "short" });
    if (w === 0) { out.push({ label, offer: m.offer, prog: m.prog, result: m.result, value: m.value, decision: m.decision }); continue; }
    const u = r();
    const prog = u < 0.45 ? pick(r, ["PRM", "CMP", "WBK", "LOY"]) : null;
    const used = prog && r() < 0.35;
    out.push({ label, prog, decision: prog ? "DIBERI" : "TIDAK DIBERI", offer: prog ? `${PROGRAMS[prog].name}` : "Tidak diberi apa-apa",
      result: prog ? (used ? "Dipakai" : "Belum dipakai") : "Tetap belanja", value: used ? round(5000 + r() * 40000, 500) : 0 });
  }
  return out;
}
