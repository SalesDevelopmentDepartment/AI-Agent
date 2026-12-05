import { esc, fmtDate, num, rpShort } from "../core/dom.js";
import { card, insight, kpi, pageHead } from "../core/ui.js";
import { bindCharts, cumulative, hbars } from "./charts.js";

export const nameOf = (world, code) => (world.programs.find((p) => p.code === code) || {}).name || code;

export function bandFor(scenarios, chosen) {
  const by = Object.fromEntries(scenarios.scenarios.map((s) => [s.name, s.series]));
  const main = (by[chosen] || []).map((p) => ({ d: p.date, v: p.net }));
  const others = ["pesimis", "optimis"].filter((n) => by[n] && n !== chosen && by[n].length === main.length);
  if (others.length < 1 || main.length < 2) return { main };
  const at = (i) => others.map((n) => by[n][i].net).concat(main[i].v);
  return { main, low: main.map((p, i) => ({ d: p.d, v: Math.min(...at(i)) })), high: main.map((p, i) => ({ d: p.d, v: Math.max(...at(i)) })) };
}

function verdict(world, t) {
  const stopped = (world.measured.decisions || []).filter((d) => d.decision.startsWith("STOP_N") || d.decision === "STOP_EARLY_HARM").length;
  const scaled = (world.measured.decisions || []).filter((d) => d.decision === "SCALE_UP_CONTROLLED" || d.decision === "STOP_EARLY_EFFICACY").length;
  const sign = t.true_net_rp >= 0 ? "menambah" : "mengurangi";
  return [`Sejak ${esc(fmtDate(world.timeline[0]?.date))}, mesin mengirim ${num(t.vouchers)} penawaran ke ${num(t.members)} member. Dengan asumsi skenario <b>${esc(world.scenario_label)}</b>, penawaran itu ${sign} kontribusi bersih sebesar <b>${esc(rpShort(Math.abs(t.true_net_rp)))}</b> dibanding tidak menjalankan mesin.`,
    `Mesin memperbesar ${num(scaled)} program yang terbukti dan menghentikan ${num(stopped)} program yang tidak menguntungkan, tanpa campur tangan manusia.`];
}

export async function render(root, ctx) {
  const w = ctx.world;
  const last = w.timeline[w.timeline.length - 1];
  const t = last.total;
  const progs = Object.entries(last.programs).map(([code, m]) => ({ label: `${code} · ${nameOf(w, code)}`, v: m.true_net_rp }))
    .sort((a, b) => b.v - a.v);
  const rpc = t.return_per_cost;
  root.innerHTML = `${pageHead("Berapa uang yang dihasilkan mesin?", `Kontribusi bersih kumulatif · skenario ${esc(w.scenario_label)}`)}
    <div class="sim-kpis">
      ${kpi("Kontribusi bersih", esc(rpShort(t.true_net_rp)), "Tambahan laba kotor dikurangi semua biaya", "Tambahan kontribusi karena member belanja lebih banyak, dikurangi diskon, biaya poin, dan biaya kanal, ditambah dana supplier.", true)}
      ${kpi("Biaya promosi", esc(rpShort(t.cost_rp)), "Diskon, poin, kanal, dikurangi dana supplier")}
      ${kpi("Hasil per Rp1 biaya", rpc === null ? "—" : "Rp" + num(rpc, 2), "Tambahan kontribusi per rupiah biaya", "Di atas Rp1 berarti biaya promosi kembali beserta tambahan laba.")}
      ${kpi("Member dijangkau", num(t.members), `${num(t.vouchers)} penawaran terkirim`)}
      ${kpi("Berhenti menerima", num(t.opted_out), "Member yang opt-out", "Opt-out meningkat bila member terlalu sering dihubungi. Mesin membatasi frekuensi kontak.")}
    </div>
    <div class="row cols-2 mt">
      ${card("Kontribusi bersih kumulatif", cumulative(w.projection?.adoption ? { main: bandFor(ctx.scenarios, ctx.scenario).main } : bandFor(ctx.scenarios, ctx.scenario), { mainLabel: "Mesin", bandLabel: "Rentang pesimis s.d. optimis", label: "Kontribusi bersih kumulatif", split: w.projection?.data_end }), { help: "Garis putus-putus nol berarti tidak menjalankan mesin. Pita menunjukkan hasil pada skenario perilaku member lain." })}
      ${card("Kontribusi bersih per mesin", hbars(progs), { help: "Mesin dengan nilai negatif adalah program yang sedang diuji atau sudah dihentikan; kerugiannya dibatasi oleh desain eksperimen." })}
    </div>
    <div class="mt">${insight("Kesimpulan", verdict(w, t), ["Semua angka adalah SIMULASI: transaksi member nyata, respons terhadap penawaran direkayasa dari histori promo PEPITO.",
      ...(w.projection?.adoption ? [`Skenario ini memakai basis member App ${num(w.projection.adoption.factor)}× lebih besar: ${num(w.projection.adoption.synthetic_members)} member rekaan menyalin pola belanja member nyata dengan jadwal digeser 1 sampai 6 minggu.`] : []),
      ...(w.projection ? [`Setelah ${esc(fmtDate(w.projection.data_end))} belanja member adalah proyeksi: member lama mengulang pola minggu yang sama tahun lalu, member baru mengulang salah satu minggu belanjanya dalam 13 minggu terakhir.`] : []), "Pilih skenario lain di atas untuk melihat hasil bila member lebih atau kurang responsif."])}</div>`;
  bindCharts(root);
}
