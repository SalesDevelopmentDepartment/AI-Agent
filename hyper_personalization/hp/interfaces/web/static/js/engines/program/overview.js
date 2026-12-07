import { esc, num, pct, rpShort } from "../../core/dom.js";
import { card, kpi, pill } from "../../core/ui.js";
import { flowDiagram } from "../../core/charts.js";

const ratio = (c) => (c.MDE_theta_H > 0 && c.upper_bound_ratio !== undefined && c.upper_bound_ratio !== null ? c.upper_bound_ratio : null);
const chosen = (p) => (p.candidates || []).find((c) => c.category === p.category && c.status === "layak");
const best = (p) => (p.candidates || []).filter((c) => ratio(c) !== null).sort((a, b) => b.upper_bound_ratio - a.upper_bound_ratio)[0];

export async function render(root, ctx) {
  const [p, a] = await Promise.all([ctx.store.get("plan"), ctx.store.get("audience")]);
  const f = Object.fromEntries((a.funnel || []).map((x) => [x.step, x.count]));
  const eligible = f["Eligible"], target = f["Terpilih targeting (S=1)"];
  const c = chosen(p), b = c || best(p);
  const go = p.status === "GO";
  const nodes = [
    { name: "Data", value: num(a.funnel?.[0]?.count), desc: "member", tone: "pos" },
    { name: "Kandidat", value: num((p.candidates || []).length), desc: "dievaluasi", tone: "pos", go: "kandidat" },
    { name: "Eligible", value: a.available ? num(eligible) : "—", desc: a.available ? esc(a.category) : "—", tone: eligible ? "pos" : "neg", go: "audiens" },
    { name: "Target", value: a.available ? num(target) : "—", desc: a.available ? `top ${pct(a.targeting.top_share, 0)} skor` : "", tone: "pos", go: "audiens" },
    { name: "Batas atas", value: b && ratio(b) !== null ? `${num(b.upper_bound_ratio, 2)}×` : "—", desc: "vs MDE", tone: b && ratio(b) >= p.threshold ? "pos" : "neg", go: "kandidat" },
    { name: "Keputusan", value: go ? "Uji" : "Tahan", desc: go ? `${num(c?.vouchers)} voucher` : "—", tone: go ? "pos" : "neg" },
  ];
  root.innerHTML = `
    <div class="row cols-3">
      ${kpi("Status", pill(p.status), go && c ? `${esc(p.category)} · ${num(c.vouchers)} voucher` : esc((p.reasons || []).join("; ")) || "Tidak ada kandidat layak", "", true)}
      ${kpi("Eligible", a.available ? num(eligible) : "—", `dari ${num(a.funnel?.[0]?.count)} member`)}
      ${kpi("Batas atas / MDE", b && ratio(b) !== null ? `${num(b.upper_bound_ratio, 2)}×` : "—", b && ratio(b) !== null ? `${esc(rpShort(b.upper_bound))} vs ${esc(rpShort(b.MDE_theta_H))}` : "")}
    </div>
    ${card("Alur keputusan", flowDiagram(nodes), { cls: "mt" })}
    ${p.rationale ? `<div class="sim-note mt">${esc(p.rationale)}</div>` : ""}`;
  root.querySelectorAll(".node[data-go]").forEach((n) => { if (n.dataset.go) n.addEventListener("click", () => ctx.go(ctx.base + n.dataset.go)); });
}
