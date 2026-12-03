import { esc, num } from "../../core/dom.js";
import { insight, pageHead, table } from "../../core/ui.js";

export async function render(root, ctx) {
  const a = await ctx.store.get("audience");
  if (!a.available) {
    root.innerHTML = `${pageHead("Siapa yang menjadi target?", "Audiens dihitung untuk kategori yang dipilih mesin")}
      <div class="card"><div class="empty">Belum ada kategori terpilih, sehingga audiens belum dihitung.</div></div>`;
    return;
  }
  const t = a.targeting;
  root.innerHTML = `${pageHead("Siapa yang menjadi target?", `Kategori ${esc(a.category)} · kebijakan ${esc(t.policy_version)}`)}
    <div class="card"><div class="card-h"><h3>Corong kelayakan</h3></div>
      ${table(a.funnel, [
        { label: "Langkah", render: (x) => esc(x.step) },
        { label: "Member", num: true, render: (x) => (x.count < 0 ? `−${num(-x.count)}` : num(x.count)) },
      ])}</div>
    <div class="mt">${insight("Catatan", [
      `Target dipilih dari ${Math.round(t.top_share * 100)}% skor tertinggi di antara member eligible; sisanya tetap ikut eksperimen sebagai strata pembanding.`,
      `Jendela pengukuran setelah voucher berakhir: ${num(t.derived_post_days)} hari.`])}</div>`;
}
