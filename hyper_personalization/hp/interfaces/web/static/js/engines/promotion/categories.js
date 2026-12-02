import { el, esc, num, pct, rp, title } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { insight, pageHead, pill, table, tip } from "../../core/ui.js";
import { pairedBars } from "../../core/charts.js";
import { categoryNarrative, evaluated, passed, requiredLift } from "./narrative.js";

const P1 = "P(Z=1|S=1)", P0 = "P(Z=1|S=0)";

function strata(st) {
  const r = (k, label) => st[k] ? `<tr><td>${label}</td><td class="num">${num(st[k].n)}</td><td class="num">${rp(st[k].mean_y)}</td><td class="num">${rp(Math.sqrt(st[k].var_y))}</td>
    <td class="num">${num(st[k].rho, 2)}</td><td class="num">${pct(st[k].rho ** 2, 0)}</td></tr>` : "";
  return `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Kelompok</th><th class="num">Member</th><th class="num">Rata-rata</th><th class="num">Simpangan</th>
    <th class="num">ρ</th><th class="num">Varians dibuang</th></tr></thead>${r("1", "Target (S=1)")}${r("0", "Non-target (S=0)")}</table></div>`;
}

function step(n, cls, head, body) {
  return `<div class="s ${cls}"><div class="k">${n}</div><h4>${head}</h4>${body}</div>`;
}

export function detailHtml(c) {
  if (!c.strata) {
    return `<div class="stepper">${step(1, "fail", "Ekonomi kategori", `<p>Margin kategori ${pct(c.margin)}. Tidak ada level diskon yang diizinkan governance yang menjaga margin setelah diskon di atas batas minimum, sehingga kategori tidak dievaluasi lebih lanjut.</p>`)}</div>`;
  }
  const s1 = c.strata["1"], d = c.designs.find((x) => x.design === c.design) || {};
  const n1 = c.n_eligible * c.top_share, zp = c.MDE_theta_H / c.SE_theta_H - c.z_final;
  const ok = c.status === "layak";
  return `<div class="stepper">
    ${step(1, "pass", "Ekonomi kategori menentukan level diskon", `<p>Margin ${pct(c.margin)}. Level diskon yang menjaga margin di atas batas: <b>${esc((c.feasible_discounts || []).join("%, "))}%</b>. Mesin memilih yang terkecil.</p>
      <div class="formula">margin setelah diskon = (margin − diskon) ÷ (1 − diskon) = (${num(c.margin, 3)} − ${num(c.discount_pct / 100, 2)}) ÷ ${num(1 - c.discount_pct / 100, 2)} = <em>${pct(c.margin_after_discount)}</em></div>`)}
    ${step(2, "pass", "Populasi eksperimen", `<p><b>${num(c.n_eligible)}</b> member memenuhi syarat. ${pct(c.top_share, 0)} skor tertinggi menjadi target (±${num(n1)}), sisanya non-target.</p>`)}
    ${step(3, "pass", "Seberapa berisik belanja member", `<p>Mesin memutar ulang periode ${esc(c.hist_window[0])} s.d. ${esc(c.hist_window[1])} tanpa promo. Ukurannya adalah kontribusi <b>seluruh belanja</b> member, agar promo yang hanya memindahkan belanja antar kategori tidak dianggap berhasil.</p>${strata(c.strata)}
      <p class="small muted mt">ρ = kedekatan belanja sebelum dan selama periode. Semakin tinggi, semakin banyak "kebisingan" yang dapat dibuang (CUPED).</p>`)}
    ${step(4, "pass", "Efek terkecil yang dapat dibuktikan", `<p>Dengan desain <b>${esc(c.design)}</b>, ${pct(d[P1], 0)} target menerima voucher dan sisanya menjadi pembanding.</p>
      <div class="formula">varians setelah CUPED = ${num(Math.sqrt(s1.var_y))}² × (1 − ${num(s1.rho ** 2, 3)}) = ${num(s1.var_adj)}
SE  = √( var ÷ (n·P) + var ÷ (n·(1−P)) ) = <em>${rp(c.SE_theta_H)}</em>
MDE = (z ${num(c.z_final, 3)} + z_power ${num(zp, 3)}) × SE = <em>${rp(c.MDE_theta_H)}</em> per member target</div>
      ${table(c.designs.map((x) => ({ ...x, on: x.design === c.design })), [
        { label: "Desain", render: (x) => esc(x.design) + (x.on ? " " + pill("PASS", "dipilih") : "") },
        { label: "Voucher target", num: true, render: (x) => pct(x[P1], 0) }, { label: "Voucher non-target", num: true, render: (x) => pct(x[P0], 0) },
        { label: "Voucher", num: true, render: (x) => num(x.vouchers) }, { label: "MDE", num: true, render: (x) => rp(x.MDE_theta_H) }])}`)}
    ${step(5, ok ? "pass" : "fail", "Uji kelayakan: apakah efek realistis cukup besar?", `
      <div class="formula">efek realistis = kontribusi ${esc(title(c.category))} per target ${rp(c.category_contribution_s1)} × asumsi kenaikan ${pct(c.assumed_lift, 0)} = <em>${rp(c.plausible_effect)}</em>
rasio = ${rp(c.plausible_effect)} ÷ ${rp(c.MDE_theta_H)} = <em>${num(c.detectability_ratio, 2)}</em>   batas ≥ ${num(c.threshold, 1)}</div>
      <div class="mt">${insight(ok ? "Lolos uji kelayakan" : "Tidak lolos uji kelayakan", [categoryNarrative(c)], [`Asumsi kenaikan ${pct(c.assumed_lift, 0)} diatur di <b>Simulasi governance</b>. Jika kenaikan ${pct(requiredLift(c), 0)} tidak realistis untuk diskon ${c.discount_pct}%, kategori ini sebaiknya tidak diuji.`])}</div>`)}
    ${step(6, ok ? "pass" : "", "Ekonomi voucher", `<div class="formula">nilai maksimum per voucher = ${c.discount_pct}% × harga rata-rata ${rp(c.avg_unit_price)} × maks unit = ${rp(c.face_value)}
eksposur maksimum = ${num(c.vouchers)} voucher × ${rp(c.face_value)} = <em>${rp(c.max_discount_liability)}</em></div>`)}
  </div>`;
}

function openDrawer(c, ctx) {
  const bg = el('<div class="drawer-bg"></div>');
  const dr = el(`<aside class="drawer"><div class="dh"><h2>${esc(title(c.category))}</h2>${pill(c.status)}<button class="btn ghost" id="x">${icon("x")}</button></div>
    <div class="db">${detailHtml(c)}<div class="mt"><button class="btn primary" id="sim">${icon("sliders")}Atur asumsi di Simulasi governance</button></div></div></aside>`);
  const close = () => { bg.remove(); dr.remove(); document.removeEventListener("keydown", esc_); };
  const esc_ = (e) => { if (e.key === "Escape") close(); };
  bg.onclick = close; dr.querySelector("#x").onclick = close;
  dr.querySelector("#sim").onclick = () => { close(); ctx.go(ctx.base + "simulasi"); };
  document.addEventListener("keydown", esc_);
  document.body.append(bg, dr);
}

export async function render(root, ctx) {
  const p = await ctx.store.get("plan");
  const b = p.baseline, rows = b.candidates || [], ev = evaluated(rows), ok = passed(rows);
  const bars = rows.map((c, i) => ({ i, label: title(c.category), a: c.plausible_effect, b: c.MDE_theta_H, ratio: c.detectability_ratio, ok: c.status === "layak" }))
    .filter((r) => r.b).sort((x, y) => (y.ratio || 0) - (x.ratio || 0));
  root.innerHTML = `${pageHead("Kategori mana yang dampaknya dapat dibuktikan?", "Setiap departemen dibandingkan: efek yang wajar diharapkan dari promo terhadap efek terkecil yang dapat dideteksi eksperimen")}
    ${insight("Hasil evaluasi", [`${ok.length} dari ${ev.length} departemen lolos uji kelayakan.` + (b.status === "GO" ? ` Mesin memilih <b>${esc(title(b.category))}</b> karena rasionya tertinggi.` : " Tidak ada departemen yang dipilih.")],
      ["Sebuah kategori lolos jika efek realistis setidaknya sebesar efek terdeteksi (rasio ≥ batas). Klik kategori untuk melihat perhitungannya."])}
    <div class="row cols-2 mt">
      <div class="card"><div class="card-h"><h3>Efek realistis vs efek terdeteksi</h3>${tip("Abu-abu: efek terkecil yang dapat dibuktikan eksperimen (MDE). Biru/hijau: efek realistis menurut asumsi governance. Kategori lolos bila batang biru/hijau melampaui abu-abu.")}<span class="sub">rasio</span></div>
        ${pairedBars(bars, { aLabel: "efek realistis", bLabel: "efek terdeteksi (MDE)", okLabel: "lolos" })}</div>
      <div class="card"><div class="card-h"><h3>Semua kandidat</h3><span class="sub">diurutkan menurut kontribusi member</span></div>
        ${table(rows, [
          { label: "Departemen", render: (c) => esc(title(c.category)) },
          { label: "Status", render: (c) => pill(c.status) },
          { label: "Margin", num: true, render: (c) => pct(c.margin) },
          { label: "Diskon", num: true, render: (c) => (c.discount_pct ? c.discount_pct + "%" : "—") },
          { label: "Rasio", num: true, render: (c) => (c.detectability_ratio ? num(c.detectability_ratio, 2) : "—") },
          { label: "Batas atas / MDE", num: true, help: "Efek per member target bila setiap member yang tadinya tidak akan membeli ternyata membeli satu kali dengan voucher ini, dibagi efek terkecil yang dapat dideteksi. Di bawah 1 berarti voucher ini mustahil terbukti.", render: (c) => (c.upper_bound_ratio !== undefined && c.upper_bound_ratio !== null ? num(c.upper_bound_ratio, 2) : "—") },
        ], { click: true })}</div>
    </div>`;
  root.querySelectorAll("tr.click").forEach((tr) => tr.addEventListener("click", () => openDrawer(rows[+tr.dataset.i], ctx)));
  root.querySelectorAll("[data-i]").forEach((n) => { if (n.tagName === "DIV") n.addEventListener("click", () => openDrawer(rows[+n.dataset.i], ctx)); });
}
