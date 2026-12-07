import { esc, num } from "../../core/dom.js";
import { table } from "../../core/ui.js";

export async function render(root, ctx) {
  const a = await ctx.store.get("audience");
  if (!a.available) {
    root.innerHTML = `<div class="card"><div class="empty">Belum ada kandidat terpilih</div></div>`;
    return;
  }
  const t = a.targeting;
  root.innerHTML = `<div class="small muted" style="margin-bottom:12px">${esc(a.category)} · kebijakan ${esc(t.policy_version)} · target top ${Math.round(t.top_share * 100)}% · jendela ukur ${num(t.derived_post_days)} hari</div>
    <div class="card"><div class="card-h"><h3>Corong audiens</h3></div>
      ${table(a.funnel, [
        { label: "Tahap", render: (x) => esc(x.step) },
        { label: "Member", num: true, render: (x) => (x.count < 0 ? `−${num(-x.count)}` : num(x.count)) },
      ])}</div>`;
}
