import { el, esc, fmtDate, num, pct, rp, rpShort, title } from "../../core/dom.js";
import { chosen, evaluated, headline, passed, requiredLift, sensitivity } from "./narrative.js";

const big = (items) => `<div class="big">${items.map(([v, l]) => `<div><b>${v}</b><span>${esc(l)}</span></div>`).join("")}</div>`;
const chips = (items) => `<div class="chips">${items.map((x) => `<span>${esc(x)}</span>`).join("")}</div>`;

export function slides(meta, o, p, g) {
  const b = p.baseline, c = chosen(b) || {}, gov = g.values;
  const ev = evaluated(b.candidates || []), ok = passed(b.candidates || []);
  const f = Object.fromEntries(o.funnel.map((x) => [x.step, x.count]));
  const target = o.funnel.find((x) => x.step.startsWith("Terpilih"))?.count;
  const s = sensitivity(b.candidates || [], gov.min_plausible_effect_to_mde);
  const h = headline(b);
  return [
    { n: "Pertanyaan bisnis", h: esc(meta.question), p: "Mesin menjawab pertanyaan ini setiap hari dengan data internal, lalu menguji jawabannya melalui eksperimen sebelum promo diteruskan." },
    { n: "1 · Data", h: "Keputusan dibangun dari transaksi member yang sebenarnya",
      p: `Periode ${fmtDate(o.data.first_date)} sampai ${fmtDate(o.data.last_date)}. Kartu member yang tercatat sebagai nomor HP ikut dipulihkan.`,
      x: big([[num(o.data.lines), "transaksi member"], [pct(o.gates.identity_share_sales, 0), "penjualan terhubung ke member"], [rpShort(o.data.net_sales), "net sales populasi"]]) },
    { n: "2 · Audiens", h: "Dari member yang terjangkau ke kelompok target",
      p: "Saat ini kanal promosi adalah aplikasi. Member yang jarang berbelanja atau tidak aktif belakangan tidak diikutkan.",
      x: big([[num(o.data.members), "member app aktif"], [num(f.Eligible), "memenuhi syarat"], [num(target), "target eksperimen"]]) },
    { n: "3 · Targeting", h: "Target: member yang relevan, tetapi belum tentu membeli tanpa dorongan",
      p: "Skor menggabungkan seberapa besar porsi belanja kategori bagi member dan seberapa jauh ia melewati siklus beli biasanya. Ini hipotesis yang akan diuji, bukan asumsi yang diterima begitu saja." },
    { n: "4 · Evaluasi kategori", h: `${ev.length} departemen dihitung, ${ok.length} layak diuji`,
      p: "Untuk setiap departemen mesin menghitung level diskon yang menjaga margin dan efek terkecil yang dapat dibuktikan dengan populasi yang ada.",
      x: chips(ok.length ? ok.map((x) => title(x.category)) : ["Tidak ada departemen yang layak"]) },
    { n: "5 · Uji kelayakan", h: b.status === "GO" ? `${esc(title(b.category))}: promo harus menambah ${pct(requiredLift(c), 0)} kontribusi kategori agar terbukti` : "Efek realistis lebih kecil dari efek yang dapat dibuktikan",
      p: b.status === "GO" ? `Efek terkecil yang dapat dibuktikan ${rp(c.MDE_theta_H)} per member target. Dengan asumsi kenaikan ${pct(gov.assumed_max_category_lift, 0)}, efek realistis ${rp(c.plausible_effect)}.` : "Menjalankan promo dalam kondisi ini menghabiskan voucher tanpa menghasilkan bukti.",
      x: b.status === "GO" ? big([[rp(c.MDE_theta_H), "efek terdeteksi"], [rp(c.plausible_effect), "efek realistis"], [num(c.detectability_ratio, 2) + "×", "rasio (batas " + num(c.threshold, 1) + ")"]]) : "" },
    { n: "6 · Rekomendasi", h: h.title, p: h.text,
      x: b.status === "GO" ? big([[num(c.vouchers), "voucher"], [rpShort(c.vouchers * (b.face_value_max || 0)), "eksposur maksimum"], [num(b.outcome_days) + " hari", "jendela pengukuran"]]) : "" },
    { n: "7 · Sensitivitas", h: s.breakeven ? `Keputusan berubah pada asumsi kenaikan ${pct(s.breakeven, 0)}` : "Sensitivitas keputusan",
      p: `Asumsi governance saat ini ${pct(gov.assumed_max_category_lift, 0)}. Asumsi inilah yang paling menentukan apakah promo dijalankan, dan merupakan penilaian bisnis yang ditetapkan manajemen.` },
    { n: "8 · Langkah berikutnya", h: "Yang dibutuhkan sebelum eksekusi",
      p: "Mesin sudah menyiapkan semua instruksi dalam mode shadow. Eksekusi menunggu keputusan berikut.",
      x: chips(["Konfirmasi asumsi kenaikan realistis", "Konfirmasi legal consent penawaran in-app", "Integrasi App untuk voucher & exposure log", "Pertimbangan kanal tambahan"]) },
  ];
}

export async function open(store, meta) {
  const [o, p, g] = await Promise.all([store.get("overview"), store.get("plan"), store.get("governance")]);
  const list = slides(meta, o, p, g);
  let i = 0;
  const ov = el(`<div class="story"><div class="bar-top"><b style="color:#fff">${esc(meta.name)}</b><span>· Mode presentasi</span><button class="x">Tutup (Esc)</button></div>
    <div class="slide"></div><div class="nav"><button data-a="-1">← Sebelumnya</button><div class="d"></div><button data-a="1">Berikutnya →</button></div></div>`);
  const draw = () => {
    const s = list[i];
    ov.querySelector(".slide").outerHTML = `<div class="slide"><div class="n">${esc(s.n)}</div><h2>${s.h}</h2><p>${s.p}</p>${s.x || ""}</div>`;
    ov.querySelector(".d").innerHTML = list.map((_, k) => `<i class="${k === i ? "on" : ""}" data-k="${k}"></i>`).join("");
    ov.querySelectorAll(".d i").forEach((d) => (d.onclick = () => { i = +d.dataset.k; draw(); }));
  };
  const move = (d) => { i = Math.max(0, Math.min(list.length - 1, i + d)); draw(); };
  const key = (e) => { if (e.key === "Escape") close(); if (e.key === "ArrowRight" || e.key === " ") move(1); if (e.key === "ArrowLeft") move(-1); };
  const close = () => { ov.remove(); document.removeEventListener("keydown", key); if (document.fullscreenElement) document.exitFullscreen().catch(() => null); };
  ov.querySelector(".x").onclick = close;
  ov.querySelectorAll("[data-a]").forEach((b) => (b.onclick = () => move(+b.dataset.a)));
  document.addEventListener("keydown", key);
  document.body.appendChild(ov);
  if (ov.requestFullscreen) ov.requestFullscreen().catch(() => null);
  draw();
}
