export const ENGINES = [
  { k: "PRM", name: "Promo Personal", offer: "Voucher roti tawar 5%" },
  { k: "WBK", name: "Ajak Kembali", offer: "Voucher belanja Rp21 rb" },
  { k: "CMP", name: "Produk Pelengkap", offer: "Coba selai 10%" },
  { k: "BND", name: "Paket Personal", offer: "Paket susu + sereal 10%" },
  { k: "LOY", name: "Poin Loyalty", offer: "Poin ganda kopi 5%" },
  { k: "SUP", name: "Promo Supplier", offer: "Kopi merek X didanai supplier" },
  { k: "AVR", name: "Pengganti Stok", offer: "Susu UHT pengganti 10%" },
];

export const GATES = [
  { key: "usul", label: "Usulan mesin", desc: "Setiap mesin aksi memeriksa syaratnya sendiri dan mengusulkan member bila cocok." },
  { key: "izin", label: "Izin", desc: "Consent marketing dan app aktif. Tanpa izin, tidak ada mesin yang boleh menghubungi." },
  { key: "kunci", label: "Kunci eksperimen", desc: "Member yang sedang di eksperimen aktif tidak disentuh mesin lain agar hasil tidak tercemar." },
  { key: "frek", label: "Batas frekuensi", desc: "Maksimal 2 penawaran per 28 hari, satu aksi utama pada satu waktu." },
  { key: "arb", label: "Arbitrase", desc: "Member 30–60 hari tidak datang dibagi tegas: lewat jadwal ≥ 1,5× ke WBK, sisanya ke PRM." },
  { key: "alok", label: "Alokasi", desc: "Antrean sesuai daya uji, berbasis nilai (NBO), atau adaptif (Thompson)." },
  { key: "eksp", label: "Eksplorasi", desc: "Saat NBO aktif, 20% keputusan diacak dengan probabilitas tercatat agar kebijakan bisa dievaluasi." },
];

export const MODES = [["antrean", "Antrean daya uji"], ["nilai", "Nilai per segmen (NBO)"], ["adaptif", "Adaptif (Thompson)"]];

export const PERSONAS = [
  { id: "rina", name: "Rina", tag: "Setia, rutin belanja", s: { days: 5, gap: 7, msgs: 0 } },
  { id: "budi", name: "Budi", tag: "Mulai menghilang", s: { days: 42, gap: 8, msgs: 0, gapCat: false, pair: false } },
  { id: "sari", name: "Sari", tag: "Favorit habis di toko", s: { days: 3, gap: 6, favOut: true }, policy: { mode: "nilai", draw: 0.64 } },
  { id: "andi", name: "Andi", tag: "Sudah 2 pesan bulan ini", s: { days: 9, gap: 10, msgs: 2 } },
  { id: "dewi", name: "Dewi", tag: "Sedang di eksperimen", s: { days: 6, gap: 9, inExp: true } },
  { id: "tono", name: "Tono", tag: "Tidak memberi izin", s: { days: 4, gap: 7, consent: false } },
];

export const BASE = { consent: true, app: true, days: 5, gap: 7, msgs: 0, inExp: false, favOut: false, priceSens: true, gapCat: true, pair: true, isNew: false, fund: false };

export const VALUE = {
  Baru: { PRM: 1500, CMP: 2800, BND: 900, LOY: 600, AVR: 2400, SUP: 1200 },
  Setia: { PRM: 4200, CMP: 3100, BND: 1800, LOY: 2600, AVR: 5200, SUP: 2000 },
  Menurun: { PRM: 2100, WBK: 6800, CMP: 900, BND: -300, LOY: -500, AVR: 1900, SUP: 600 },
  Hilang: { PRM: -1200, WBK: 3900, CMP: -800, BND: -900, LOY: -1500, AVR: -400, SUP: -600 },
  "Rutin tanpa promo": { PRM: -900, CMP: -300, BND: -500, LOY: -200, AVR: -100, SUP: -400 },
};
export const WEIGHT = { PRM: 0.25, WBK: 0.2, CMP: 0.15, BND: 0.15, LOY: 0.1, SUP: 0.1, AVR: 0.1 };

export const rupiah = (v) => `${v < 0 ? "−" : ""}Rp${Math.abs(v).toLocaleString("id-ID")}`;
const pct = (v) => v.toLocaleString("id-ID", { maximumFractionDigits: 2 });

export function profile(s) {
  const ratio = s.gap ? s.days / s.gap : 0;
  const stage = s.isNew ? "Baru" : ratio >= 3 && s.days >= 60 ? "Hilang" : ratio >= 1.5 || s.days > 45 ? "Menurun" : "Setia";
  return { ratio, stage };
}

function propose(e, s, p) {
  const active = s.days <= 60;
  switch (e.k) {
    case "PRM": return active ? [true, `Aktif, lewat jadwal ${pct(p.ratio)}×`] : [false, "Tidak datang lebih dari 60 hari"];
    case "WBK": return s.days >= 30 && s.days <= 180 && p.ratio >= 1.5 ? [true, `Tidak datang ${s.days} hari, ${pct(p.ratio)}× jadwalnya`] : [false, s.days < 30 ? "Masih datang dalam 30 hari" : "Belum lewat 1,5× jadwal khas"];
    case "CMP": return active && s.gapCat ? [true, "Ada kategori yang dibeli di tempat lain"] : [false, active ? "Tidak ada celah kategori" : "Tidak aktif"];
    case "BND": return active && s.pair ? [true, "Beli dua produk berpasangan secara terpisah"] : [false, active ? "Tidak ada pasangan yang cocok" : "Tidak aktif"];
    case "LOY": return active && !s.priceSens ? [true, "Tidak peka harga, poin lebih cocok"] : [false, active ? "Peka harga, poin kurang menarik" : "Tidak aktif"];
    case "SUP": return s.fund && active ? [true, "Ada dana supplier untuk kategori favorit"] : [false, s.fund ? "Tidak aktif" : "Belum ada daftar dana supplier"];
    case "AVR": return s.favOut && active ? [true, "Produk favorit habis di toko langganan"] : [false, "Produk favorit tersedia"];
    default: return [false, ""];
  }
}

export function decide(s, policy) {
  const p = profile(s);
  const rows = ENGINES.map((e) => ({ e, cells: [], alive: true }));
  const trace = [];
  const kill = (r, col, why) => { r.cells[col] = { st: "no", why }; r.alive = false; };
  const pass = (r, col, why) => { r.cells[col] = { st: "ok", why }; };
  const dim = (r, col) => { r.cells[col] = { st: "dim", why: "Sudah gugur sebelumnya" }; };
  const step = (col, fn) => rows.forEach((r) => (r.alive ? fn(r) : dim(r, col)));

  rows.forEach((r) => { const [ok, why] = propose(r.e, s, p); (ok ? pass : kill)(r, 0, why); });
  const n0 = rows.filter((r) => r.alive).length;
  trace.push({ ok: n0 > 0, t: n0 ? `${n0} mesin mengusulkan member ini: ${rows.filter((r) => r.alive).map((r) => r.e.k).join(", ")}` : "Tidak ada mesin yang mengusulkan member ini" });

  const izin = s.consent && s.app;
  step(1, (r) => (izin ? pass(r, 1, "Consent dan app aktif") : kill(r, 1, s.consent ? "App tidak aktif" : "Tidak memberi izin marketing")));
  if (n0) trace.push({ ok: izin, t: izin ? "Izin marketing dan app aktif" : "Tidak ada izin, semua usulan dibatalkan" });

  step(2, (r) => (s.inExp ? kill(r, 2, "Sedang di eksperimen aktif mesin lain") : pass(r, 2, "Tidak sedang di eksperimen")));
  if (izin && n0) trace.push({ ok: !s.inExp, t: s.inExp ? "Terkunci: sedang di eksperimen aktif, tidak boleh disentuh" : "Tidak ada kunci eksperimen" });

  const frek = s.msgs < 2;
  step(3, (r) => (frek ? pass(r, 3, `${s.msgs} dari 2 penawaran dalam 28 hari`) : kill(r, 3, "Sudah 2 penawaran dalam 28 hari")));
  if (izin && n0 && !s.inExp) trace.push({ ok: frek, t: frek ? `Kuota kontak tersisa ${2 - s.msgs} dari 2` : "Batas 2 penawaran per 28 hari tercapai" });

  const overlap = s.days >= 30 && s.days <= 60;
  step(4, (r) => {
    if (!overlap || !["PRM", "WBK"].includes(r.e.k)) return pass(r, 4, overlap ? "Tidak terkena arbitrase" : "Di luar irisan 30–60 hari");
    const toW = p.ratio >= 1.5;
    if ((r.e.k === "WBK") === toW) pass(r, 4, `Diarbitrase ke ${toW ? "WBK" : "PRM"}`); else kill(r, 4, `Diarbitrase ke ${toW ? "WBK" : "PRM"}`);
  });
  const alive = rows.filter((r) => r.alive);
  if (overlap && alive.length) trace.push({ ok: true, t: `Irisan 30–60 hari: rasio ${pct(p.ratio)}× → milik ${p.ratio >= 1.5 ? "WBK" : "PRM"}` });

  let winner = null, none = false, note = "";
  const mode = policy.mode === "nilai" && !policy.nboReady ? "antrean" : policy.mode;
  if (policy.mode === "nilai" && !policy.nboReady) note = "NBO masih tidur (bukti < 2 mesin), alokasi kembali ke antrean.";
  const val = (k) => VALUE[p.stage][k] ?? 0;
  if (alive.length) {
    if (mode === "antrean") {
      for (const r of alive) {
        if (winner) { kill(r, 5, `Sudah diambil ${winner.e.k} di antrean`); continue; }
        if (policy.full.includes(r.e.k)) { kill(r, 5, "Kuota daya uji sudah terpenuhi, diteruskan ke mesin berikutnya"); continue; }
        winner = r; pass(r, 5, "Urutan antrean pertama yang kuotanya belum penuh");
      }
      trace.push({ ok: !!winner, t: winner ? `Antrean: ${winner.e.k} mengambil member ini${policy.full.length ? ` (kuota ${policy.full.join(", ")} penuh)` : ""}` : "Semua mesin di antrean sudah penuh kuotanya" });
    } else if (mode === "nilai") {
      const best = alive.reduce((a, b) => (val(b.e.k) > val(a.e.k) ? b : a));
      if (val(best.e.k) <= 0) { none = true; alive.forEach((r) => kill(r, 5, `Nilai ${rupiah(val(r.e.k))} ≤ 0 untuk segmen ${p.stage}`)); }
      else alive.forEach((r) => (r === best ? pass(r, 5, `Nilai tertinggi ${rupiah(val(r.e.k))} per member`) : kill(r, 5, `Nilai ${rupiah(val(r.e.k))} < ${rupiah(val(best.e.k))}`)));
      winner = none ? null : best;
      trace.push({ ok: !none, t: none ? `Semua nilai ≤ 0 di segmen ${p.stage}: pilih tanpa aksi` : `NBO segmen ${p.stage}: ${best.e.k} bernilai ${rupiah(val(best.e.k))} per member` });
    } else {
      const tot = alive.reduce((a, r) => a + WEIGHT[r.e.k], 0);
      let acc = 0;
      for (const r of alive) {
        const w = WEIGHT[r.e.k] / tot;
        if (!winner && policy.draw < acc + w) { winner = r; pass(r, 5, `Terpilih undian berbobot (porsi ${pct(w * 100)}%)`); }
        else kill(r, 5, `Tidak terpilih (porsi ${pct(w * 100)}%)`);
        acc += w;
      }
      trace.push({ ok: true, t: `Thompson: undian ${pct(policy.draw)} memilih ${winner.e.k}` });
    }
  }
  const exploring = mode === "nilai" && policy.draw < 0.2 && (alive.length > 0);
  rows.forEach((r) => {
    if (!alive.includes(r)) { if (!r.cells[5]) dim(r, 5); dim(r, 6); return; }
    if (r !== winner) { if (r.cells[5]?.st !== "no") dim(r, 5); dim(r, 6); }
  });
  if (exploring) {
    const pool = [...alive, null];
    const pick = pool[Math.floor(((policy.draw * 97.3) % 1) * pool.length)];
    const prop = (0.2 / pool.length + (pick === (none ? null : winner) ? 0.8 : 0)).toFixed(2).replace(".", ",");
    if (winner && pick !== winner) { winner.cells[6] = { st: "no", why: "Diganti oleh eksplorasi" }; }
    if (pick) { pick.cells[6] = { st: "win", why: `Dipilih eksplorasi, propensitas ${prop}` }; }
    trace.push({ ok: true, t: `Eksplorasi: undian ${pct(policy.draw)} < 0,2 → ${pick ? pick.e.k : "tanpa aksi"} (propensitas ${prop} tercatat)` });
    winner = pick; none = !pick; note = note || "Keputusan ini hasil eksplorasi: diacak dengan probabilitas tercatat untuk evaluasi off-policy.";
  } else {
    if (winner) winner.cells[6] = { st: "win", why: mode === "nilai" ? `Tidak dieksplorasi (undian ${pct(policy.draw)} ≥ 0,2)` : "Eksplorasi hanya pada mode nilai" };
    if (mode === "nilai" && alive.length) trace.push({ ok: true, t: `Tidak dieksplorasi: undian ${pct(policy.draw)} ≥ 0,2` });
  }
  const final = winner
    ? { kind: "give", title: winner.e.offer, sub: `${winner.e.k} · ${winner.e.name}`, why: winner.cells[0].why }
    : { kind: "hold", title: "Tidak diberi apa-apa", sub: exploring ? "Hasil eksplorasi" : none ? "Keputusan NBO" : "Tidak ada kandidat yang lolos", why: trace.filter((t) => !t.ok).map((t) => t.t)[0] || "Semua nilai tidak positif untuk segmen ini" };
  return { p, rows, trace, final, note, mode };
}
