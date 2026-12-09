import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, table } from "../core/ui.js";
import { icon } from "../core/icons.js";
import { hbars, multiLine } from "./charts.js";

const memberText = (n) => (n >= 1e6 ? `${num(n / 1e6, 2)} juta` : `${num(Math.round(n / 1000))} ribu`);

function ladder(il) {
  const sc = il.scenarios;
  const vals = il.unlock.filter((u) => u.feasible).map((u) => u.members_needed).concat(sc.map((s) => s.members));
  const max = Math.max(...vals) * 1.08;
  const X = (v) => Math.min(100, (100 * v) / max).toFixed(2);
  const now = il.basis.members_active;
  const marks = sc.map((s, i) => `<i class="mk" style="left:${X(s.members)}%"></i>`).join("") + `<i class="mk now" style="left:${X(now)}%"></i>`;
  const head = `<div class="rk-need-r hd"><div>Mesin</div><div class="bar-h">${sc.map((s, i) => `<span style="left:${X(s.members)}%">${i + 1}</span>`).join("")}</div><div class="v">Butuh member</div><div class="ok">${sc.map((s, i) => `<span>${i + 1}</span>`).join("")}</div></div>`;
  const rows = il.unlock.map((u, i) => {
    const ok = sc.map((s) => (s.engines[u.code] || {}).pass);
    const bar = u.feasible
      ? `<div class="bar"><span style="width:${X(u.members_needed)}%"></span>${marks}</div>`
      : `<div class="bar na">${marks}<em>${esc(u.members_needed ? "Perlu rancangan uji baru" : "Butuh data promo supplier")}</em></div>`;
    const v = u.members_needed ? `±${memberText(u.members_needed)}` : "—";
    return `<div class="rk-need-r" style="--i:${i}"><div class="who"><span class="rk-code">${esc(u.code)}</span><b>${esc(u.name)}</b></div>${bar}
      <div class="v">${esc(v)}</div><div class="ok">${ok.map((x) => `<span class="${x ? "y" : "n"}">${icon(x ? "check" : "x")}</span>`).join("")}</div></div>`;
  }).join("");
  return `<div class="rk-need">${head}${rows}</div>
    <p class="rk-foot">Mesin berjalan bila efek yang realistis cukup besar untuk terukur (rasio efek/MDE ≥ 1). Rasio naik seiring akar jumlah member yang layak. Rasio awal diambil dari run mesin nyata; member baru diasumsikan berperilaku seperti member sekarang. Garis tegas: ${esc(memberText(now))} member aktif saat ini.</p>`;
}

function outcome(il, chosen) {
  return `<div class="rk-sc3">${il.scenarios.map((s, i) => {
    const chips = il.unlock.map((u) => `<span class="rk-chip ${s.running.includes(u.code) ? "pos" : ""}">${esc(u.code)}</span>`).join("");
    const more = s.factor > 1.0001 ? ` · ${num(s.factor, 1)}× sekarang` : "";
    return `<div class="sc ${s.name === chosen ? "on" : ""}" style="--i:${i}">
      <div class="h"><span class="n">${i + 1}</span><div><b>${esc(s.label)}</b><small>${esc(memberText(s.members))} member aktif${more}</small></div></div>
      <div class="chips">${chips}</div>
      <div class="blk"><span>Per tahun, saat mesin sudah berjalan penuh</span>
        <div class="kv"><em>Tambahan sales</em><b>${esc(rpShort(s.run_rate.inc_sales))}</b></div>
        <div class="kv lead"><em>Tambahan margin bersih</em><b>${esc(rpShort(s.run_rate.net))}</b></div>
        <small>Rentang margin ${esc(rpShort(s.conservative.net))} – ${esc(rpShort(s.optimistic.net))} · biaya diskon ${esc(rpShort(s.run_rate.cost))}</small></div>
      <div class="blk"><span>Tahun pertama, termasuk masa uji</span>
        <div class="kv"><em>Tambahan sales</em><b>${esc(rpShort(s.year1.inc_sales))}</b></div>
        <div class="kv"><em>Margin bersih</em><b>${esc(rpShort(s.year1.net))}</b></div></div>
      <div class="blk mass"><span>Pembanding: diskon ${num(il.assumptions.promo_massal.diskon_pct)}% ke semua member, ${num(il.assumptions.promo_massal.gelombang_per_tahun)}× setahun</span>
        <div class="kv"><em>Tambahan sales</em><b>${esc(rpShort(s.mass.inc_sales))}</b></div>
        <div class="kv"><em>Margin bersih</em><b class="${s.mass.net < 0 ? "rk-neg" : ""}">${esc(rpShort(s.mass.net))}</b></div></div>
    </div>`;
  }).join("")}</div>`;
}

function basis(il) {
  const b = il.basis, u = il.assumptions.umum;
  const real = [["Member aktif", num(b.members_active)], ["Member App", num(b.members_app)], ["Belanja 12 bulan terakhir", num(b.buyers)],
    ["Sales member 12 bulan", rpShort(b.member_sales_365)], ["Sales toko 12 bulan", rpShort(b.store_sales_365)], ["Margin kotor", pct(b.margin, 1)],
    ["Rata-rata belanja per kunjungan", `App ${rpShort(b.basket_app)} · non-App ${rpShort(b.basket_non_app)}`]];
  const asm = [["Penawaran dilihat · App", pct(u.dilihat_app, 0)], ["Voucher kasir dilihat · tanpa App", pct(u.dilihat_kasir, 0)],
    ["Gagal terkirim", pct(u.gagal_terkirim, 0)], ["Memakai voucher bila memang akan belanja", pct(u.pakai_bila_memang_belanja, 0)],
    ["Belanja yang hanya dimajukan", pct(u.porsi_hanya_dimajukan, 0)], ["Holdout pembanding di produksi", pct(u.holdout_produksi, 0)]];
  const dl = (rows) => `<dl class="rk-kv">${rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>`;
  const eng = Object.entries(il.assumptions.mesin).map(([code, m]) => ({ code, ...m }));
  const tbl = table(eng, [
    { label: "Mesin", render: (r) => `<span class="rk-code">${esc(r.code)}</span> ${esc(r.nama)}` },
    { label: "Treatment", render: (r) => `<span class="small">${esc(r.cara)}</span>` },
    { label: "Target per siklus", num: true, render: (r) => pct(r.porsi_target, 0) },
    { label: "Siklus", num: true, render: (r) => `${num(r.siklus_hari)} hari` },
    { label: "Memang akan beli", num: true, render: (r) => pct(r.peluang_memang_beli, 0) },
    { label: "Tambahan beli", num: true, render: (r) => pct(r.tambahan_beli, 0) },
  ]);
  return `<div class="rk-grid two">${card("Data nyata", dl(real), { sub: `s.d. ${esc(fmtDate(b.data_end))}` })}${card("Asumsi respons", dl(asm), { sub: "Dapat diubah" })}</div>
    ${card("Asumsi per mesin", `${tbl}<p class="rk-foot">Tambahan beli dihitung dari member yang melihat penawaran. Diskon tiap mesin mengikuti diskon terkecil yang lolos uji di skenario itu. Rentang margin memakai respons ½× sampai 2×.</p>`, { cls: "mt" })}`;
}

function illustration(w, ctx, lines, rows) {
  const il = w.illustration;
  return `<div class="rk-ilus-note">${icon("info")}<span>${esc(il.note)}</span></div>
    ${card("Berapa member yang dibutuhkan tiap mesin", ladder(il), { cls: "mt", sub: "1 · 2 · 3 = skenario" })}
    ${card("Tambahan sales dan margin per skenario", outcome(il, ctx.scenario), { cls: "mt" })}
    ${card("Margin bersih kumulatif per skenario", `<div class="rk-ilus-chart">${multiLine(lines, ctx.scenario)}</div>`, { cls: "mt", sub: "Tahun pertama, termasuk masa uji" })}
    <div class="mt">${basis(il)}</div>`;
}

const PARAMS = {
  adoption_factor: ["Basis member App", (v) => `${num(v)}× member nyata (rekaan)`],
  supplier_promos: ["Promo supplier rekaan", (v) => `${num(v.length)} promo · ${pct(v[0]?.funded_share || 0, 0)} diskon didanai supplier`],
  slope_multiplier: ["Kepekaan terhadap diskon", (v) => `${num(v, 1)}× hasil kalibrasi`],
  promo_awareness: ["Member yang tahu promo toko saat kalibrasi", pct],
  discovery_trial: ["Mencoba kategori baru dari voucher discovery 10%", pct],
  view_rate: ["Peluang penawaran dilihat", pct],
  pos_view_rate: ["Peluang voucher kasir dilihat (member tanpa app)", pct],
  delivery_failure_rate: ["Gagal terkirim", pct],
  redeem_if_buying: ["Memakai voucher bila memang akan belanja", pct],
  new_trip_share: ["Belanja tambahan menjadi kunjungan baru", pct],
  pull_forward_share: ["Belanja yang hanya dimajukan", pct],
  reminder_log_odds: ["Efek pengingat tanpa diskon", (v) => num(v, 2)],
  points_perceived_value: ["Nilai poin di mata member", (v) => `${num(v * 100)}% dari diskon setara`],
  points_cost_ratio: ["Biaya poin bagi PEPITO", (v) => `${num(v * 100)}% dari diskon setara`],
  bundle_attach: ["Member membeli pasangan bundle", pct],
  personal_timing_view_boost: ["Tambahan dilihat dengan jadwal personal", pct],
  fatigue_view_decay: ["Penurunan perhatian per penawaran tambahan", pct],
  optout_base: ["Opt-out dasar per penawaran", (v) => pct(v, 2)],
  optout_per_contact: ["Tambahan opt-out per penawaran dalam 28 hari", (v) => pct(v, 2)],
};
const STRAT = { tanpa_promo: "Tanpa promosi", massal: "Promo massal ke semua", acak: "Promo ke member acak", target_tanpa_uji: "Target tanpa uji", mesin: "Mesin" };

function assumptions(a) {
  const rows = Object.entries(PARAMS).filter(([k]) => a[k] !== undefined).map(([k, [label, f]]) => ({ label, value: f(a[k]) }));
  return `<dl class="rk-kv">${rows.map((r) => `<div><dt>${esc(r.label)}</dt><dd>${esc(r.value)}</dd></div>`).join("")}</dl>`;
}

function comparison(c, scenario) {
  const s = c && c.scenarios && c.scenarios[scenario];
  if (!s || !s.strategies) return "";
  const rows = Object.entries(s.strategies).map(([k, v]) => ({ label: STRAT[k] || k, v: v.mean, hl: k === "mesin" }));
  return `${hbars(rows)}<p class="rk-foot">Rata-rata margin bersih per periode · ${num(c.starts?.length || 0)} tanggal mulai × ${num(c.seeds)} ulangan · data s.d. ${esc(fmtDate(c.data_through))} · mesin unggul atas promo massal ${pct(s.machine_beats_mass || 0, 0)}</p>`;
}

function results(rows, chosen) {
  return `<div class="rk-scen"><div class="hd"><span class="nm">Skenario</span><span class="c">Biaya</span><span>Margin bersih</span></div>${rows.map((r) => `<div class="${r.name === chosen ? "on" : ""}"><span class="nm"><i></i>${esc(r.label)}${r.name === chosen ? "<em>Dipilih</em>" : ""}</span>
    <span class="c">${esc(rpShort(r.cost))}</span><b class="${r.net < 0 ? "rk-neg" : ""}">${esc(rpShort(r.net))}</b></div>`).join("")}</div>`;
}

export async function render(root, ctx) {
  const w = ctx.world;
  const rows = ctx.scenarios.scenarios.map((s) => { const last = s.series[s.series.length - 1] || {}; return { ...s, net: last.net, cost: last.cost }; });
  const lines = ctx.scenarios.scenarios.map((s) => ({ name: s.name, label: s.label, points: s.series.map((p) => ({ d: p.date, v: p.net })) }));
  if (w.illustration) { root.innerHTML = illustration(w, ctx, lines, rows); return; }
  const cmp = comparison(w.comparison, ctx.scenario);
  const main = card("Margin bersih kumulatif per skenario", `<div class="rk-scen-body">${multiLine(lines, ctx.scenario)}${results(rows, ctx.scenario)}</div>`, { cls: cmp ? "" : "rk-wide" });
  root.innerHTML = `${cmp ? `<div class="rk-grid rk-main">${main}${card("Perbandingan strategi", cmp, { sub: esc(w.scenario_label) })}</div>` : main}
    ${card(`Asumsi · ${w.scenario_label}`, `${assumptions(w.assumptions)}<p class="rk-foot">Kalibrasi ${num(w.calibration.categories)} kategori · ${esc(fmtDate(w.calibration.as_of))}</p>`, { cls: "mt" })}`;
}
