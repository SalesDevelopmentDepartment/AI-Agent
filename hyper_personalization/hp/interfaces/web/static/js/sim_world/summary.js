import { esc, num, rpShort } from "../core/dom.js";
import { card, kpi } from "../core/ui.js";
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

export async function render(root, ctx) {
  const w = ctx.world;
  const last = w.timeline[w.timeline.length - 1];
  const t = last.total;
  const progs = Object.entries(last.programs).map(([code, m]) => ({ label: `${code} · ${nameOf(w, code)}`, v: m.true_net_rp }))
    .sort((a, b) => b.v - a.v);
  const rpc = t.return_per_cost;
  root.innerHTML = `<h2 class="page-title">Ringkasan · ${esc(w.scenario_label)}</h2>
    <div class="sim-kpis">
      ${kpi("Margin bersih", esc(rpShort(t.true_net_rp)), "Setelah diskon, poin, dan kanal", "", true)}
      ${kpi("Biaya", esc(rpShort(t.cost_rp)), "Diskon, poin, kanal, dikurangi dana supplier")}
      ${kpi("Return per Rp1 biaya", rpc === null ? "—" : "Rp" + num(rpc, 2))}
      ${kpi("Member", num(t.members), `${num(t.vouchers)} penawaran`)}
      ${kpi("Opt-out", num(t.opted_out))}
    </div>
    <div class="row cols-2 mt">
      ${card("Margin bersih kumulatif", cumulative(w.projection?.adoption ? { main: bandFor(ctx.scenarios, ctx.scenario).main } : bandFor(ctx.scenarios, ctx.scenario), { mainLabel: "Mesin", bandLabel: "Pesimis – optimis", label: "Margin bersih kumulatif", split: w.projection?.data_end }))}
      ${card("Margin bersih per mesin", hbars(progs))}
    </div>`;
  bindCharts(root);
}
