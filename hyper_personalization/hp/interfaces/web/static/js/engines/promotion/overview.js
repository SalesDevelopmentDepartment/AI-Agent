import { esc, fmtDate, num, pct, rp, rpShort, title } from "../../core/dom.js";
import { card, kpi, pill } from "../../core/ui.js";
import { flowDiagram, sensitivityChart } from "../../core/charts.js";
import { chosen, evaluated, passed, requiredLift, sensitivity } from "./narrative.js";

export async function render(root, ctx) {
  const [o, p, g] = await Promise.all([ctx.store.get("overview"), ctx.store.get("plan"), ctx.store.get("governance")]);
  const b = p.baseline, gov = g.values, c = chosen(b) || {};
  const cands = b.candidates || [], ev = evaluated(cands), ok = passed(cands);
  const f = Object.fromEntries(o.funnel.map((x) => [x.step, x.count]));
  const eligible = f.Eligible, target = o.funnel.find((x) => x.step.startsWith("Terpilih"))?.count;
  const go = b.status === "GO";
  const sens = sensitivity(cands, gov.min_plausible_effect_to_mde);
  const exposure = (c.vouchers || 0) * (b.face_value_max || 0);
  const nodes = [
    { name: "Data", value: num(o.data.lines), desc: `${fmtDate(o.data.first_date)} – ${fmtDate(o.data.last_date)}`, tone: o.gates.failures.length ? "neg" : "pos", go: "#/platform/data" },
    { name: "Audiens", value: num(eligible), desc: `dari ${num(o.data.members)} member`, tone: eligible ? "pos" : "neg", go: "audiens" },
    { name: "Target", value: num(target), desc: `top ${pct(o.targeting.top_share, 0)} skor`, tone: "pos", go: "audiens" },
    { name: "Kandidat", value: `${ev.length}`, desc: "dievaluasi", tone: ev.length ? "pos" : "neg", go: "kandidat" },
    { name: "Kelayakan", value: `${ok.length} lolos`, desc: "rasio ≥ batas", tone: ok.length ? "pos" : "neg", go: "kandidat" },
    { name: "Keputusan", value: go ? esc(title(b.category)) : "Tahan", desc: go ? `${c.discount_pct}% · ${esc(c.design || "")}` : "—", tone: go ? "pos" : "neg", go: "eksekusi" },
    { name: "Eksekusi", value: go ? num(c.vouchers) : "—", desc: go ? "voucher" : "—", tone: go ? "warn" : "idle", go: "eksekusi" },
    { name: "Evaluasi", value: go ? `${num(b.outcome_days)} hari` : "—", desc: "jendela ukur", tone: "idle", go: "eksekusi" },
  ];
  root.innerHTML = `
    <div class="row cols-6">
      ${kpi("Status", pill(b.status), go ? `${esc(title(b.category))} · ${c.discount_pct}%` : "Tidak ada kandidat layak", "", true)}
      ${kpi("Member", num(o.data.members))}
      ${kpi("Memenuhi syarat", num(eligible), pct(eligible / o.data.members, 0))}
      ${kpi("Target", num(target))}
      ${kpi("MDE", go ? rp(c.MDE_theta_H) : "—", "per member")}
      ${kpi("Eksposur maks.", go ? rpShort(exposure) : "Rp0", go ? `kenaikan wajib ${pct(requiredLift(c), 0)}` : "")}
    </div>
    ${card("Alur keputusan", `<div class="legend" style="margin-bottom:10px"><span><i style="background:var(--pos)"></i>lolos</span><span><i style="background:var(--neg)"></i>berhenti</span><span><i style="background:var(--warn)"></i>menunggu</span><span><i style="background:var(--idle)"></i>belum</span></div>${flowDiagram(nodes)}`, { cls: "mt" })}
    <div class="row cols-2 mt">
      ${card("Sensitivitas asumsi kenaikan", sensitivityChart(sens.points, gov.assumed_max_category_lift, sens.breakeven, { currentLabel: "saat ini", thresholdLabel: "titik balik", xLabel: "asumsi kenaikan" }))}
      ${card("Parameter kunci", `<div class="stack">
        ${row("Asumsi kenaikan", pct(gov.assumed_max_category_lift, 0), "#/platform/governance")}
        ${row("Consent penawaran", "Diasumsikan dari aktivasi App", "#/platform/data")}
        ${row("Kanal", `App · ${num(o.data.members)} member`, "audiens")}
        ${row("Sales terhubung member", pct(o.gates.identity_share_sales), "#/platform/data")}
      </div>`)}
    </div>`;
  const to = (t) => (t.startsWith("#") ? t : ctx.base + t);
  root.querySelectorAll(".flow .node").forEach((n) => n.addEventListener("click", () => ctx.go(to(n.dataset.go))));
  root.querySelectorAll("[data-goto]").forEach((n) => n.addEventListener("click", () => ctx.go(to(n.dataset.goto))));
}

function row(k, v, target) {
  return `<div class="field" style="grid-template-columns:minmax(0,1fr) auto;cursor:pointer" data-goto="${target}"><span class="small muted">${esc(k)}</span><b class="small">${esc(v)}</b></div>`;
}
