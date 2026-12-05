import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, insight, pageHead, table } from "../core/ui.js";
import { hbars } from "./charts.js";

const PARAMS = {
  adoption_factor: ["Basis member App", (v) => `${num(v)}× member nyata (rekaan)`],
  supplier_promos: ["Promo supplier rekaan", (v) => `${num(v.length)} promo · ${pct(v[0]?.funded_share || 0, 0)} diskon didanai supplier`],
  slope_multiplier: ["Kepekaan terhadap diskon", (v) => `${num(v, 1)}× hasil kalibrasi`],
  promo_awareness: ["Member yang tahu promo toko saat kalibrasi", pct],
  discovery_trial: ["Mencoba kategori baru dari voucher discovery 10%", pct],
  view_rate: ["Peluang penawaran dilihat", pct],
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
  return table(rows, [{ label: "Asumsi", render: (r) => esc(r.label) }, { label: "Nilai", num: true, render: (r) => esc(r.value) }]);
}

function comparison(c, scenario) {
  const s = c && c.scenarios && c.scenarios[scenario];
  if (!s || !s.strategies) return `<div class="empty">Jalankan <code>hp sim-proof</code> untuk membandingkan mesin dengan cara promosi lain.</div>`;
  const rows = Object.entries(s.strategies).map(([k, v]) => ({ label: STRAT[k] || k, v: v.mean, hl: k === "mesin" }));
  return `${hbars(rows)}<p class="small muted">Rata-rata kontribusi bersih per periode promosi di atas ${num(c.starts?.length || 0)} tanggal mulai dan ${num(c.seeds)} pengulangan, data s.d. ${esc(fmtDate(c.data_through))}. Mesin lebih baik dari promo massal pada ${pct(s.machine_beats_mass || 0, 0)} pengulangan.</p>`;
}

export async function render(root, ctx) {
  const w = ctx.world;
  const rows = ctx.scenarios.scenarios.map((s) => { const last = s.series[s.series.length - 1] || {}; return { ...s, net: last.net, cost: last.cost }; });
  const nol = rows.find((r) => r.name === "nol");
  root.innerHTML = `${pageHead("Bagaimana bila asumsi kami salah?", "Skenario perilaku member dan asumsinya")}
    ${insight("Membaca skenario", ["Respons member terhadap penawaran tidak bisa diamati sebelum App dan POS tersambung, jadi dunia simulasi memakai beberapa skenario. Skenario dasar dikalibrasi dari histori promo PEPITO; pesimis dan optimis memberi batas bawah dan atas yang wajar.",
      nol ? `Pada skenario <b>efek nol</b> (penawaran sama sekali tidak memengaruhi belanja), kontribusi bersih mesin ${esc(rpShort(nol.net))}: kerugian terbatas pada biaya uji karena mesin menghentikan program yang tidak terbukti.` : "Skenario efek nol belum dibangun. Tambahkan --scenario nol agar terlihat bahwa mesin tidak mengarang keuntungan."])}
    <div class="row cols-2 mt">
      ${card("Hasil per skenario", table(rows, [
        { label: "Skenario", render: (r) => `${r.name === ctx.scenario ? "<b>" : ""}${esc(r.label)}${r.name === ctx.scenario ? "</b>" : ""}` },
        { label: "Biaya promosi", num: true, render: (r) => esc(rpShort(r.cost)) },
        { label: "Kontribusi bersih", num: true, render: (r) => esc(rpShort(r.net)) },
      ]))}
      ${card(`Asumsi skenario ${w.scenario_label}`, `${assumptions(w.assumptions)}<p class="small muted">Kepekaan diskon per kategori dikalibrasi dari ${num(w.calibration.categories)} kategori promo historis (kalibrasi ${esc(fmtDate(w.calibration.as_of))}). Promo toko hanya diketahui sebagian member, sehingga efeknya tampak encer di histori; kepekaan untuk member yang melihat voucher personal dikoreksi dengan membaginya dengan porsi member yang tahu promo.</p>`)}
    </div>
    ${card(`Dibanding cara promosi lain · ${w.scenario_label}`, comparison(w.comparison, ctx.scenario), { cls: "mt", help: "Dari hp sim-proof: setiap strategi dijalankan di dunia simulasi yang sama dengan asumsi perilaku yang sama." })}`;
}
