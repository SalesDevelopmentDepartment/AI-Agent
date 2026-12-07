import { esc, num, pct, rp, rpShort } from "../../core/dom.js";
import { card, kpi, pill } from "../../core/ui.js";
import { flowDiagram } from "../../core/charts.js";

const chosen = (p) => (p.candidates || []).find((c) => c.discount_pct === p.discount_pct && c.status === "layak");
const best = (p) => (p.candidates || []).filter((c) => c.MDE_theta_H > 0 && c.upper_bound_ratio !== undefined && c.upper_bound_ratio !== null)
  .sort((a, b) => b.upper_bound_ratio - a.upper_bound_ratio)[0];

export async function render(root, ctx) {
  const [p, a] = await Promise.all([ctx.store.get("plan"), ctx.store.get("audience")]);
  const f = Object.fromEntries(a.funnel.map((x) => [x.step, x.count]));
  const eligible = f["Mulai menjauh (eligible)"], target = f["Terpilih targeting (S=1)"];
  const c = chosen(p), b = c || best(p);
  const go = p.status === "GO";
  const nodes = [
    { name: "Data", value: num(a.funnel[0].count), desc: "member", tone: "pos" },
    { name: "Mulai menjauh", value: num(eligible), desc: `${a.targeting.min_lapse_days}–${a.targeting.max_lapse_days} hari`, tone: eligible ? "pos" : "neg", go: "audiens" },
    { name: "Prioritas", value: num(target), desc: `top ${pct(a.targeting.top_share, 0)} skor`, tone: "pos", go: "audiens" },
    { name: "Diskon", value: go ? `${p.discount_pct}%` : "—", desc: go ? "terkecil yang lolos" : "tidak lolos", tone: go ? "pos" : "neg", go: "kandidat" },
    { name: "Batas atas", value: b ? `${num(b.upper_bound_ratio, 2)}×` : "—", desc: "vs MDE", tone: b && b.upper_bound_ratio >= p.threshold ? "pos" : "neg", go: "kandidat" },
    { name: "Keputusan", value: go ? "Uji" : "Tahan", desc: go ? `${num(c?.vouchers)} voucher` : "—", tone: go ? "pos" : "neg" },
  ];
  const reasons = (p.reasons || []).map(esc).join("; ");
  root.innerHTML = `
    <div class="row cols-3">
      ${kpi("Status", pill(p.status), go && c ? `diskon ${c.discount_pct}% · maks ${esc(rp(p.max_discount_rp))}` : reasons || "Tidak ada kandidat layak", "", true)}
      ${kpi("Mulai menjauh", num(eligible), `dari ${num(a.funnel[0].count)} member`)}
      ${kpi("Target", num(target), `median ${esc(rpShort(a.targeting.value_target))} vs ${esc(rpShort(a.targeting.value_other))}`)}
    </div>
    <div class="row cols-2 mt">
      ${kpi("Batas atas / MDE", b ? `${num(b.upper_bound_ratio, 2)}×` : "—", b ? `${esc(rpShort(b.upper_bound))} vs ${esc(rpShort(b.MDE_theta_H))}` : "")}
      ${kpi("Data per", esc(a.as_of))}
    </div>
    ${card("Alur keputusan", flowDiagram(nodes), { cls: "mt" })}`;
  root.querySelectorAll(".node[data-go]").forEach((n) => { if (n.dataset.go) n.addEventListener("click", () => ctx.go(ctx.base + n.dataset.go)); });
}
