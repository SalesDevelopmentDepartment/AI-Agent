import { esc, num, pct, rp, rpShort } from "../../core/dom.js";
import { insight, pageHead, pill, table, tip } from "../../core/ui.js";

function bars(rows, threshold) {
  const max = Math.max(1, ...rows.flatMap((c) => [c.plausible_effect || 0, c.MDE_theta_H || 0, c.upper_bound || 0]));
  const bar = (v, color) => `<div style="height:8px;width:${(100 * Math.max(v || 0, 0)) / max}%;background:${color};border-radius:4px"></div>`;
  return `<div class="stack">${rows.map((c) => `<div style="display:grid;grid-template-columns:90px minmax(0,1fr) 90px;gap:12px;align-items:center">
      <div class="small"><b>${c.discount_pct}%</b></div>
      <div style="display:flex;flex-direction:column;gap:3px">${bar(c.MDE_theta_H, "var(--ink-4)")}${bar(c.upper_bound, "var(--brand-2)")}${bar(c.plausible_effect, c.status === "layak" ? "var(--pos)" : "var(--brand)")}</div>
      <div class="small num" style="text-align:right">${c.detectability_ratio !== undefined ? num(c.detectability_ratio, 2) + "×" : "—"}</div></div>`).join("")}
    <div class="legend mt"><span><i style="background:var(--ink-4)"></i>Efek terkecil yang dapat dibuktikan (MDE)</span><span><i style="background:var(--brand-2)"></i>Batas atas voucher</span>
      <span><i style="background:var(--brand)"></i>Efek realistis</span><span><i style="background:var(--pos)"></i>Lolos (rasio ≥ ${num(threshold, 1)})</span></div></div>`;
}

export async function render(root, ctx) {
  const p = await ctx.store.get("plan");
  const rows = p.candidates || [];
  const ev = rows.filter((c) => c.MDE_theta_H > 0);
  const ok = rows.filter((c) => c.status === "layak");
  root.innerHTML = `${pageHead("Tingkat diskon mana yang dampaknya dapat dibuktikan?", "Setiap tingkat diskon diuji dari yang terkecil yang menjaga margin toko")}
    ${insight("Hasil evaluasi", [`${ok.length} dari ${rows.length} tingkat diskon lolos uji kelayakan.` + (p.status === "GO" ? ` Mesin memilih diskon <b>${p.discount_pct}%</b>.` : " Tidak ada tingkat diskon yang dipilih.")],
      [`Efek realistis = ${pct(p.assumed_max_lift, 0)} × kontribusi member target pada periode yang sama${p.upper_bound_gate ? ", dibatasi batas atas voucher" : ""}.`,
        `Batas atas = efek bila setiap member target yang tadinya tidak akan datang ternyata datang sekali dengan voucher (potongan maksimal ${esc(rp(p.max_discount_rp))}).`,
        "Diskon lebih besar tidak menaikkan batas atas, karena voucher sekali pakai paling banyak menambah satu kunjungan; diskonnya justru menjadi biaya."])}
    <div class="mt">
      <div class="card"><div class="card-h"><h3>Efek realistis, batas atas, dan MDE</h3>${tip("Tingkat diskon lolos bila efek realistis setidaknya sebesar MDE dikali batas governance.")}<span class="sub">rasio</span></div>
        ${ev.length ? bars(ev, p.threshold) : '<div class="empty">Tidak ada tingkat diskon yang sampai tahap perhitungan desain.</div>'}</div>
      <div class="card mt"><div class="card-h"><h3>Semua tingkat diskon</h3></div>
        ${table(rows, [
          { label: "Diskon", render: (c) => (c.discount_pct ? `${c.discount_pct}%` : "—") },
          { label: "Status", render: (c) => pill(c.status) },
          { label: "Margin setelah diskon", num: true, render: (c) => (c.margin_after_discount !== undefined ? pct(c.margin_after_discount) : "—") },
          { label: "Eligible", num: true, render: (c) => num(c.n_eligible) },
          { label: "MDE", num: true, render: (c) => (c.MDE_theta_H ? esc(rpShort(c.MDE_theta_H)) : "—") },
          { label: "Batas atas / MDE", num: true, render: (c) => (c.MDE_theta_H > 0 && c.upper_bound_ratio !== undefined && c.upper_bound_ratio !== null ? num(c.upper_bound_ratio, 2) : "—") },
          { label: "Voucher", num: true, render: (c) => num(c.vouchers) },
          { label: "Potongan per voucher", num: true, render: (c) => (c.face_value ? esc(rpShort(c.face_value)) : "—") },
        ])}</div>
    </div>
    ${p.status !== "GO" && p.reasons?.length ? `<div class="mt">${insight("Alasan mesin", p.reasons.map((r) => esc(r)))}</div>` : ""}
    ${p.rationale ? `<div class="mt">${insight("Rasional keputusan", [esc(p.rationale)])}</div>` : ""}`;
}
