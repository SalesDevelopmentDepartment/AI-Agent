import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card } from "../core/ui.js";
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

export function stat(label, value, note = "", cls = "") {
  return `<div class="rk-stat ${cls}"><span>${esc(label)}</span><b>${value}</b>${note ? `<small>${note}</small>` : ""}</div>`;
}

function funnel(t) {
  const steps = [["Penawaran", t.vouchers], ["Terkirim", t.delivered], ["Dilihat", t.viewed], ["Ditukar", t.redeemed], ["Inkremental", t.incremental]];
  const top = steps[0][1] || 1;
  return `<div class="rk-funnel">${steps.map(([k, v], i) => {
    const prev = i ? steps[i - 1][1] : null;
    return `<div class="fs" style="--i:${i}"><div class="fh"><span>${esc(k)}</span>${prev ? `<em>${esc(pct(prev ? v / prev : 0, 0))}</em>` : ""}</div>
      <b>${num(v)}</b><div class="fb"><i style="width:${Math.max(1.5, (100 * v) / top).toFixed(1)}%"></i></div></div>`;
  }).join("")}</div>`;
}

export async function render(root, ctx) {
  const w = ctx.world;
  const last = w.timeline[w.timeline.length - 1];
  const t = last.total;
  const progs = Object.entries(last.programs).map(([code, m]) => ({ code, label: nameOf(w, code), v: m.true_net_rp })).sort((a, b) => b.v - a.v);
  const rpc = t.return_per_cost;
  const series = w.projection?.adoption ? { main: bandFor(ctx.scenarios, ctx.scenario).main } : bandFor(ctx.scenarios, ctx.scenario);
  root.innerHTML = `
    <div class="rk-stats">
      ${stat("Tambahan sales", esc(rpShort(t.inc_sales_rp)), "Belanja yang terjadi karena penawaran", "lead")}
      ${stat("Margin bersih", esc(rpShort(t.true_net_rp)), "Setelah diskon, poin, dan kanal", t.true_net_rp < 0 ? "neg" : "lead")}
      ${stat("Biaya", esc(rpShort(t.cost_rp)), "Dikurangi dana supplier")}
      ${stat("Return per Rp1 biaya", rpc === null ? "—" : "Rp" + num(rpc, 2))}
      ${stat("Member", num(t.members), `${num(t.vouchers)} penawaran · ${num(t.opted_out)} opt-out`)}
    </div>
    <div class="rk-grid rk-main mt">
      ${card("Margin bersih kumulatif", cumulative(series, { mainLabel: "Mesin", bandLabel: "Pesimis – optimis", label: "Margin bersih kumulatif", split: w.projection?.data_end }), { sub: `s.d. ${esc(fmtDate(last.date))}` })}
      ${card("Margin bersih per mesin", hbars(progs), { sub: `${progs.length} mesin` })}
    </div>
    ${card("Alur penawaran", funnel(t), { cls: "mt", sub: "Persentase dari tahap sebelumnya" })}`;
  bindCharts(root);
}
