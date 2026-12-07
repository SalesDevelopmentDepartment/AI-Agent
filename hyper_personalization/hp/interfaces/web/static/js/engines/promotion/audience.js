import { esc, num, pct, title } from "../../core/dom.js";
import { card, kpi } from "../../core/ui.js";
import { gainCurve } from "../../core/charts.js";

export async function render(root, ctx) {
  const o = await ctx.store.get("overview");
  const top = o.funnel[0].count || 1;
  const eligible = o.funnel.find((x) => x.step === "Eligible")?.count || 0;
  const target = o.funnel.find((x) => x.step.startsWith("Terpilih"))?.count || 0;
  const rows = o.funnel.map((x) => {
    const drop = x.count < 0, v = Math.abs(x.count);
    const name = x.step.replace("Gugur: ", "");
    return `<div class="fr ${drop ? "drop" : ""}"><div class="nm">${drop ? "− " : ""}${esc(name)}</div>
      <div class="bar"><i style="width:${Math.max(0.6, (100 * v) / top)}%"></i></div><div class="v">${drop ? "−" : ""}${num(v)}</div></div>`;
  }).join("");
  const q = o.targeting.score_quantiles || [];
  root.innerHTML = `
    <div class="row cols-3">
      ${kpi("Terjangkau", num(top), "member App")}
      ${kpi("Memenuhi syarat", num(eligible), pct(eligible / top, 0), "", true)}
      ${kpi("Target", num(target), `top ${pct(o.targeting.top_share, 0)} skor`, "", true)}
    </div>
    ${card("Corong audiens", `<div class="funnel">${rows}</div>`, { cls: "mt", sub: `Referensi: ${esc(title(o.reference_category))}` })}
    <div class="row cols-2 mt">
      ${card("Bobot waktu", `${gainCurve()}<div class="small muted">Sumbu x: hari sejak beli ÷ interval beli</div>`)}
      ${card("Skor targeting", `<div class="row cols-3" style="gap:10px">${kpi("Median", num(q[0], 3))}${kpi("P80", num(q[1], 3))}${kpi("P95", num(q[2], 3))}</div>
        <div class="formula mt">skor = afinitas × bobot waktu
target = top ${pct(o.targeting.top_share, 0)} skor
jendela ukur = 14 + ${num(o.targeting.derived_post_days)} hari</div>
        <div class="small muted">Kebijakan <code>${esc(o.targeting.policy_version)}</code></div>`)}
    </div>`;
}
