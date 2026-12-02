import { esc, num, pct, rp, rpShort } from "../../core/dom.js";
import { insight, kpi, pill } from "../../core/ui.js";
import { flowDiagram } from "../../core/charts.js";

const chosen = (p) => (p.candidates || []).find((c) => c.discount_pct === p.discount_pct && c.status === "layak");
const best = (p) => (p.candidates || []).filter((c) => c.MDE_theta_H > 0 && c.upper_bound_ratio !== undefined && c.upper_bound_ratio !== null)
  .sort((a, b) => b.upper_bound_ratio - a.upper_bound_ratio)[0];

function headline(p) {
  const c = chosen(p);
  if (p.status === "GO" && c) {
    return { title: `Uji voucher belanja ${c.discount_pct}% untuk ${num(c.vouchers)} member yang mulai menjauh`,
      text: `Voucher berlaku untuk semua kategori dengan potongan maksimal ${esc(rp(p.max_discount_rp))}. Sebagian member target menerima voucher, sisanya menjadi pembanding, lalu mesin memutuskan sendiri apakah diteruskan.` };
  }
  if (p.status === "POSTPONE") return { title: "Eksperimen win-back ditunda", text: esc((p.reasons || []).join("; ")) };
  const b = best(p);
  const why = b && p.upper_bound_gate && b.upper_bound_ratio < p.threshold
    ? `Bahkan bila setiap member target yang tadinya tidak akan datang ternyata datang sekali, efeknya hanya ${esc(rpShort(b.upper_bound))} per member, sedangkan efek terkecil yang dapat dibuktikan ${esc(rpShort(b.MDE_theta_H))}.`
    : "Efek yang realistis lebih kecil dari efek terkecil yang dapat dibuktikan eksperimen.";
  const reasons = (p.candidates || []).map((x) => x.status).filter((s) => s && s !== "layak");
  if (!b && reasons.length) return { title: "Tahan win-back: belum ada voucher yang dapat diuji", text: `Alasan per tingkat diskon: ${esc([...new Set(reasons)].join("; "))}.` };
  return { title: "Tahan win-back: belum ada voucher yang dampaknya dapat dibuktikan", text: why + " Menjalankan voucher dalam kondisi ini menghabiskan diskon tanpa menghasilkan bukti." };
}

export async function render(root, ctx) {
  const [p, a] = await Promise.all([ctx.store.get("plan"), ctx.store.get("audience")]);
  const f = Object.fromEntries(a.funnel.map((x) => [x.step, x.count]));
  const eligible = f["Mulai menjauh (eligible)"], target = f["Terpilih targeting (S=1)"];
  const c = chosen(p), b = c || best(p), h = headline(p);
  const go = p.status === "GO";
  const nodes = [
    { name: "Data", value: num(a.funnel[0].count), desc: "member dalam populasi kanal", tone: "pos" },
    { name: "Mulai menjauh", value: num(eligible), desc: `kunjungan terakhir ${a.targeting.min_lapse_days}–${a.targeting.max_lapse_days} hari`, tone: eligible ? "pos" : "neg", go: "audiens",
      help: "Member yang biasa belanja (minimal 4 kunjungan setahun) tetapi kunjungan terakhirnya sudah lewat dari jarak kunjungan biasanya." },
    { name: "Prioritas", value: num(target), desc: `${pct(a.targeting.top_share, 0)} skor tertinggi`, tone: "pos", go: "audiens",
      help: "Skor = seberapa jauh lewat dari jarak kunjungan khas × nilai kontribusi 12 bulan." },
    { name: "Diskon", value: go ? `${p.discount_pct}%` : "—", desc: go ? "terkecil yang lolos" : "tidak ada yang lolos", tone: go ? "pos" : "neg", go: "diskon",
      help: "Tingkat diskon diuji dari yang terkecil yang menjaga margin toko." },
    { name: "Batas atas", value: b ? `${num(b.upper_bound_ratio, 2)}×` : "—", desc: "dibanding MDE", tone: b && b.upper_bound_ratio >= p.threshold ? "pos" : "neg", go: "diskon",
      help: "Efek bila setiap member target yang tadinya tidak akan datang ternyata datang sekali, dibagi efek terkecil yang dapat dibuktikan." },
    { name: "Keputusan", value: go ? "Uji" : "Tahan", desc: go ? `${num(c?.vouchers)} voucher` : "tidak ada voucher", tone: go ? "pos" : "neg" },
  ];
  root.innerHTML = `
    <div class="hero"><div class="eyebrow">Rekomendasi mesin win-back · data per ${esc(a.as_of)}</div>
      <h2>${esc(h.title)}</h2><p>${h.text}</p>
      <div class="verdict">${pill(p.status)}<b>${go ? "Siap diuji dalam eksperimen terkontrol" : "Tidak ada voucher yang dikirim"}</b></div></div>
    <div class="row cols-3 mt">
      ${kpi("Member mulai menjauh", num(eligible), `dari ${num(a.funnel[0].count)} member`, "Eligible win-back: kunjungan terakhir dalam rentang hari yang ditetapkan dan cukup sering belanja sebelumnya.")}
      ${kpi("Target prioritas", num(target), `nilai median ${esc(rpShort(a.targeting.value_target))} vs ${esc(rpShort(a.targeting.value_other))} non-target`, "Kontribusi 12 bulan median target dibanding member eligible lain.", true)}
      ${kpi("Batas atas / MDE", b ? `${num(b.upper_bound_ratio, 2)}×` : "—", b ? `batas atas ${esc(rpShort(b.upper_bound))} · MDE ${esc(rpShort(b.MDE_theta_H))}` : "", "Di bawah 1 berarti voucher ini mustahil terbukti menguntungkan lewat eksperimen.")}
    </div>
    <div class="card mt"><div class="card-h"><h3>Alur keputusan</h3></div>${flowDiagram(nodes)}</div>
    <div class="mt">${insight("Cara kerja win-back", [
      "Mesin win-back berjalan berdampingan dengan mesin promosi. Keduanya saling membaca kunci kontak, sehingga satu member hanya menerima satu aksi dalam satu waktu.",
      `Voucher berlaku untuk semua kategori, dengan potongan maksimal ${esc(rp(p.max_discount_rp))}. Ukuran keberhasilan dan aturan keputusannya sama dengan mesin promosi: kontribusi bersih seluruh belanja, dua tahap, dan hurdle governance.`])}</div>`;
  root.querySelectorAll(".node[data-go]").forEach((n) => { if (n.dataset.go) n.addEventListener("click", () => ctx.go(ctx.base + n.dataset.go)); });
}
