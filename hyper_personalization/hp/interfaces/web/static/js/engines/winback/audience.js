import { esc, num, pct, rpShort } from "../../core/dom.js";
import { kpi, table } from "../../core/ui.js";

function funnel(steps) {
  const top = steps[0].count || 1;
  return `<div class="funnel">${steps.map((x) => {
    const drop = x.count < 0, v = Math.abs(x.count);
    return `<div class="fr ${drop ? "drop" : ""}"><div class="nm">${drop ? "− " : ""}${esc(x.step.replace("Gugur: ", ""))}</div>
      <div class="bar"><i style="width:${Math.max(0.6, (100 * v) / top)}%"></i></div><div class="v">${drop ? "−" : ""}${num(v)}</div></div>`;
  }).join("")}</div>`;
}

function recency(bins) {
  const max = Math.max(1, ...bins.map((b) => b.eligible));
  return table(bins, [
    { label: "Kunjungan terakhir", key: "label" },
    { label: "Eligible", num: true, render: (b) => num(b.eligible) },
    { label: "", render: (b) => `<div style="display:flex;gap:2px;height:10px;min-width:80px"><div style="width:${(100 * b.target) / max}%;background:var(--brand);border-radius:3px"></div><div style="width:${(100 * (b.eligible - b.target)) / max}%;background:var(--ink-4);opacity:.6;border-radius:3px"></div></div>` },
    { label: "Target", num: true, render: (b) => num(b.target) },
  ]) + `<div class="legend mt"><span><i style="background:var(--brand)"></i>Target</span><span><i style="background:var(--ink-4);opacity:.6"></i>Non-target</span></div>`;
}

export async function render(root, ctx) {
  const a = await ctx.store.get("audience");
  const t = a.targeting, g = t.overdue_gain, q = t.overdue_quantiles || [];
  const f = Object.fromEntries(a.funnel.map((x) => [x.step, x.count]));
  const eligible = f["Mulai menjauh (eligible)"], target = f["Terpilih targeting (S=1)"];
  root.innerHTML = `
    <div class="row cols-3">
      ${kpi("Member", num(a.funnel[0].count), "App")}
      ${kpi("Mulai menjauh", num(eligible), pct(eligible / (a.funnel[0].count || 1), 1), "", true)}
      ${kpi("Target", num(target), `top ${pct(t.top_share, 0)} skor`, "", true)}
    </div>
    <div class="row cols-2 mt">
      <div class="card"><div class="card-h"><h3>Corong audiens</h3></div>${funnel(a.funnel)}</div>
      <div class="card"><div class="card-h"><h3>Hari sejak kunjungan terakhir</h3></div>${recency(a.recency)}</div>
    </div>
    <div class="card mt"><div class="card-h"><h3>Skor targeting</h3></div>
      <div class="formula">skor = bobot keterlambatan × bobot nilai
keterlambatan = hari sejak kunjungan ÷ jarak kunjungan khas · penuh ${num(g.full_from, 1)}–${num(g.full_to, 1)}×
nilai = kontribusi 12 bulan · median target ${esc(rpShort(t.value_target))} · non-target ${esc(rpShort(t.value_other))}
target = top ${pct(t.top_share, 0)} skor · kuartil keterlambatan ${q.map((x) => num(x, 1) + "×").join(" · ")}
jendela ukur = 14 + ${num(t.derived_post_days)} hari</div>
      <div class="small muted">Kebijakan <code>${esc(t.policy_version)}</code></div></div>`;
}
