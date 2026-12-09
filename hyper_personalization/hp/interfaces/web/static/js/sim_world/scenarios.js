import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card } from "../core/ui.js";
import { hbars, multiLine } from "./charts.js";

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
  const cmp = comparison(w.comparison, ctx.scenario);
  const main = card("Margin bersih kumulatif per skenario", `<div class="rk-scen-body">${multiLine(lines, ctx.scenario)}${results(rows, ctx.scenario)}</div>`, { cls: cmp ? "" : "rk-wide" });
  root.innerHTML = `${cmp ? `<div class="rk-grid rk-main">${main}${card("Perbandingan strategi", cmp, { sub: esc(w.scenario_label) })}</div>` : main}
    ${card(`Asumsi · ${w.scenario_label}`, `${assumptions(w.assumptions)}<p class="rk-foot">Kalibrasi ${num(w.calibration.categories)} kategori · ${esc(fmtDate(w.calibration.as_of))}</p>`, { cls: "mt" })}`;
}
