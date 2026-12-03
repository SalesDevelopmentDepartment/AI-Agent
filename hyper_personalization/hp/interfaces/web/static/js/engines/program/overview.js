import { esc, num, pct, rpShort } from "../../core/dom.js";
import { insight, kpi, pill } from "../../core/ui.js";
import { flowDiagram } from "../../core/charts.js";

const ratio = (c) => (c.MDE_theta_H > 0 && c.upper_bound_ratio !== undefined && c.upper_bound_ratio !== null ? c.upper_bound_ratio : null);
const chosen = (p) => (p.candidates || []).find((c) => c.category === p.category && c.status === "layak");
const best = (p) => (p.candidates || []).filter((c) => ratio(c) !== null).sort((a, b) => b.upper_bound_ratio - a.upper_bound_ratio)[0];

function headline(p, meta) {
  const c = chosen(p);
  if (p.status === "GO" && c) {
    return { title: `Uji ${esc(meta.name.toLowerCase())} untuk kategori ${esc(p.category)}: ${num(c.vouchers)} voucher`,
      text: `Sebagian member target menerima penawaran, sisanya menjadi pembanding. Mesin memutuskan sendiri apakah diteruskan berdasarkan kontribusi bersih.` };
  }
  if (p.status === "POSTPONE") return { title: "Eksperimen ditunda", text: esc((p.reasons || []).join("; ")) };
  const b = best(p);
  if (b && p.upper_bound_gate && b.upper_bound_ratio < p.threshold) {
    return { title: "Tahan: belum ada kandidat yang dampaknya dapat dibuktikan",
      text: `Kandidat terbaik (${esc(b.category)}) hanya mencapai batas atas ${esc(rpShort(b.upper_bound))} per member, sedangkan efek terkecil yang dapat dibuktikan ${esc(rpShort(b.MDE_theta_H))}.` };
  }
  return { title: "Tahan: belum ada kandidat yang layak diuji", text: esc((p.reasons || []).join("; ")) || "Lihat evaluasi kandidat untuk alasan per kategori." };
}

export async function render(root, ctx) {
  const [p, a] = await Promise.all([ctx.store.get("plan"), ctx.store.get("audience")]);
  const meta = ctx.meta;
  const f = Object.fromEntries((a.funnel || []).map((x) => [x.step, x.count]));
  const eligible = f["Eligible"], target = f["Terpilih targeting (S=1)"];
  const c = chosen(p), b = c || best(p), h = headline(p, meta);
  const go = p.status === "GO";
  const nodes = [
    { name: "Data", value: num(a.funnel?.[0]?.count), desc: "member dalam populasi kanal", tone: "pos" },
    { name: "Kandidat", value: num((p.candidates || []).length), desc: "kategori dievaluasi", tone: "pos", go: "kandidat" },
    { name: "Eligible", value: a.available ? num(eligible) : "—", desc: a.available ? `kategori ${esc(a.category)}` : "belum ada kategori terpilih", tone: eligible ? "pos" : "neg", go: "audiens" },
    { name: "Target", value: a.available ? num(target) : "—", desc: a.available ? `${pct(a.targeting.top_share, 0)} skor tertinggi` : "", tone: "pos", go: "audiens" },
    { name: "Batas atas", value: b && ratio(b) !== null ? `${num(b.upper_bound_ratio, 2)}×` : "—", desc: "dibanding MDE", tone: b && ratio(b) >= p.threshold ? "pos" : "neg", go: "kandidat" },
    { name: "Keputusan", value: go ? "Uji" : "Tahan", desc: go ? `${num(c?.vouchers)} voucher` : "tidak ada voucher", tone: go ? "pos" : "neg" },
  ];
  root.innerHTML = `
    <div class="hero"><div class="eyebrow">Rekomendasi mesin ${esc(meta.code)} · data per ${esc(a.as_of)}</div>
      <h2>${h.title}</h2><p>${h.text}</p>
      <div class="verdict">${pill(p.status)}<b>${go ? "Siap diuji dalam eksperimen terkontrol" : "Tidak ada voucher yang dikirim"}</b></div></div>
    <div class="row cols-3 mt">
      ${kpi("Member eligible", a.available ? num(eligible) : "—", `dari ${num(a.funnel?.[0]?.count)} member`, "Member yang memenuhi aturan kelayakan mesin ini untuk kategori terpilih.")}
      ${kpi("Target prioritas", a.available ? num(target) : "—", a.available ? `nilai median ${esc(rpShort(a.targeting.value_target))} vs ${esc(rpShort(a.targeting.value_other))} non-target` : "", "Kontribusi 12 bulan median target dibanding member eligible lain.", true)}
      ${kpi("Batas atas / MDE", b && ratio(b) !== null ? `${num(b.upper_bound_ratio, 2)}×` : "—", b && ratio(b) !== null ? `batas atas ${esc(rpShort(b.upper_bound))} · MDE ${esc(rpShort(b.MDE_theta_H))}` : "", "Di bawah 1 berarti penawaran ini mustahil terbukti menguntungkan lewat eksperimen.")}
    </div>
    <div class="card mt"><div class="card-h"><h3>Alur keputusan</h3></div>${flowDiagram(nodes)}</div>
    ${p.rationale ? `<div class="mt">${insight("Rasional keputusan", [esc(p.rationale)])}</div>` : ""}
    <div class="mt">${insight("Cara kerja", [
      "Mesin ini berjalan berdampingan dengan mesin promosi dan mesin aksi lain. Semua saling membaca kunci kontak dan alokasi NBA, sehingga satu member hanya menerima satu aksi dalam satu waktu.",
      "Ukuran keberhasilan dan aturan keputusannya sama dengan mesin promosi: kontribusi bersih seluruh belanja, dua tahap, dan hurdle governance."])}</div>`;
  root.querySelectorAll(".node[data-go]").forEach((n) => { if (n.dataset.go) n.addEventListener("click", () => ctx.go(ctx.base + n.dataset.go)); });
}
