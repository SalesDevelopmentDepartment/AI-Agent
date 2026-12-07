import { esc, fmtDate } from "../../core/dom.js";
import { openMarkdown } from "../../core/modal.js";
import { card } from "../../core/ui.js";
import { contact, events, fairness, fairnessBenefit, freshness, funnel, guardrail, portfolio, production, registry } from "./assurance_parts.js";

export async function render(root, ctx) {
  const d = await ctx.store.get("assurance");
  if (!d.available) {
    root.innerHTML = `<div class="card"><div class="small muted">Belum ada data</div><pre class="small">uv run hp shadow</pre></div>`;
    return;
  }
  const a = d.active;
  const ref = a ? `${esc(a.experiment_id)} · mulai ${esc(fmtDate(a.t0))} · evaluasi ${esc(fmtDate(a.evaluate_on))}` : "Tidak ada uji aktif";
  root.innerHTML = `<p class="small muted" style="margin-top:0">${ref} · status <b>${esc(d.status)}</b> ${d.data?.stale ? "" : "· " + freshness(d.data)}</p>
    ${d.data?.stale ? freshness(d.data) : ""}
    <div class="row cols-2 mt">
      ${card("Guardrail", guardrail(a), { sub: "GRD" })}
      ${card("Exposure & funnel", funnel(a), { sub: "EXL" })}
    </div>
    <div class="mt">${card("Fairness · akses", fairness(a?.fairness, a?.fairness_table), { sub: "FAI" })}</div>
    <div class="mt">${card("Fairness · dampak", fairnessBenefit(d.fairness_benefit), { sub: "FAI" })}</div>
    <div class="mt">${card("Contact policy", contact(d.contact), { sub: "CPL" })}</div>
    <div class="mt">${card("Registry", registry(d.registry), { sub: "MLO" })}</div>
    <div class="mt">${card("Kumulatif vs global holdout", portfolio(d.portfolio), { sub: "HLD · EXE" })}</div>
    <div class="row cols-2 mt">
      ${card("Holdout & drift produksi", production(d.production), { sub: "HLD · MLO" })}
      ${card("Log assurance", events(d.events), { sub: `${d.events.length} terakhir` })}
    </div>`;
  root.querySelectorAll(".as-card").forEach((b) => b.addEventListener("click", () => {
    const r = d.registry[Number(b.dataset.i)];
    openMarkdown(`Model card · ${r.policy_version}`, r.card);
  }));
}
