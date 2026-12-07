import { esc, num, pct, rpShort } from "../../core/dom.js";
import { pill, table } from "../../core/ui.js";

const label = (c) => [c.category, c.anchor ? `jangkar ${c.anchor}` : "", c.discount_pct ? `${c.discount_pct}%` : ""].filter(Boolean).join(" · ");

export async function render(root, ctx) {
  const p = await ctx.store.get("plan");
  const rows = p.candidates || [];
  const ok = rows.filter((c) => c.status === "layak");
  root.innerHTML = `<div class="small muted" style="margin-bottom:12px">${ok.length} dari ${rows.length} lolos${p.status === "GO" ? ` · dipilih <b>${esc(p.category)}</b>` : ""} · batas rasio ${num(p.threshold, 1)}×</div>
    <div class="card"><div class="card-h"><h3>Kandidat</h3></div>
      ${table(rows, [
        { label: "Kandidat", render: (c) => esc(label(c)) },
        { label: "Status", render: (c) => pill(c.status) },
        { label: "Margin", num: true, render: (c) => (c.margin !== undefined && c.margin !== null ? pct(c.margin) : "—") },
        { label: "Eligible", num: true, render: (c) => num(c.n_eligible) },
        { label: "MDE", num: true, render: (c) => (c.MDE_theta_H ? esc(rpShort(c.MDE_theta_H)) : "—") },
        { label: "Batas atas", num: true, render: (c) => (c.upper_bound ? esc(rpShort(c.upper_bound)) : "—") },
        { label: "Batas atas / MDE", num: true, render: (c) => (c.MDE_theta_H > 0 && c.upper_bound_ratio !== undefined && c.upper_bound_ratio !== null ? num(c.upper_bound_ratio, 2) : "—") },
        { label: "Voucher", num: true, render: (c) => num(c.vouchers) },
      ])}</div>
    ${p.status !== "GO" && p.reasons?.length ? `<div class="sim-note mt">${p.reasons.map((r) => esc(r)).join("<br>")}</div>` : ""}`;
}
