import { esc, fmtDate } from "../../core/dom.js";
import { openMarkdown } from "../../core/modal.js";
import { card, pageHead } from "../../core/ui.js";
import { contact, events, fairness, fairnessBenefit, freshness, funnel, guardrail, portfolio, production, registry } from "./assurance_parts.js";

export async function render(root, ctx) {
  const d = await ctx.store.get("assurance");
  if (!d.available) {
    root.innerHTML = `${pageHead("Apakah keputusan mesin aman, adil, dan terukur?", "Belum ada state mesin")}
      <p class="muted">Jalankan <code>uv run hp shadow</code> atau <code>uv run hp run</code> agar mesin menulis state.</p>`;
    return;
  }
  const a = d.active;
  const ref = a ? `${esc(a.experiment_id)} · mulai ${esc(fmtDate(a.t0))} · evaluasi ${esc(fmtDate(a.evaluate_on))}` : "tidak ada eksperimen aktif";
  root.innerHTML = `${pageHead("Apakah keputusan mesin aman, adil, dan terukur?", "Guardrail, funnel, fairness, registry, holdout, dan drift dari state mesin terbaru")}
    <p class="small muted">Eksperimen: ${ref}. Status mesin: <b>${esc(d.status)}</b>. ${d.data?.stale ? "" : freshness(d.data)}</p>
    ${d.data?.stale ? freshness(d.data) : ""}
    <div class="row cols-2 mt">
      ${card("Guardrail", guardrail(a), { help: "Stockout SKU uji, opt-out, dan komplain dipantau setiap hari. Guardrail tanpa sumber data dilaporkan, bukan dianggap aman.", sub: "GRD" })}
      ${card("Exposure & funnel", funnel(a), { help: "Ditetapkan oleh mesin, terkirim dari log loyalty, dilihat dari App, ditukar dari transaksi POS.", sub: "EXL" })}
    </div>
    <div class="mt">${card("Fairness", fairness(a?.fairness, a?.fairness_table), { help: "Akses ke offer di antara member yang memenuhi syarat per kelompok. Coverage ditampilkan terpisah.", sub: "FAI" })}</div>
    <div class="mt">${card("Dampak per kelompok", fairnessBenefit(d.fairness_benefit), { help: "Dampak bersih offer per kelompok dari evaluasi eksperimen terakhir. Kelompok dengan dampak negatif signifikan ditandai.", sub: "FAI" })}</div>
    <div class="mt">${card("Contact policy", contact(d.contact), { help: "Satu aksi utama per member, batas frekuensi offer per periode, dan siapa yang sedang dikunci oleh eksperimen atau kebijakan produksi.", sub: "CPL" })}</div>
    <div class="mt">${card("Registry kebijakan", registry(d.registry), { help: "Setiap kebijakan yang diluncurkan tercatat dengan versi kode, konfigurasi, data, desain, dan rencana rollback.", sub: "MLO" })}</div>
    <div class="mt">${card("Nilai kumulatif vs global holdout", portfolio(d.portfolio), { help: "Seluruh kebijakan produksi, termasuk yang sudah dihentikan, dibandingkan dengan global holdout yang tidak pernah menerima offer personal. Business case memakai batas bawah CI.", sub: "HLD · EXE" })}</div>
    <div class="row cols-2 mt">
      ${card("Produksi: holdout & drift", production(d.production), { help: "Kebijakan yang lolos eksperimen dibandingkan dengan global holdout setiap 28 hari; distribusi fitur dibandingkan dengan saat diuji.", sub: "HLD · MLO" })}
      ${card("Peristiwa assurance", events(d.events), { sub: `${d.events.length} terakhir` })}
    </div>`;
  root.querySelectorAll(".as-card").forEach((b) => b.addEventListener("click", () => {
    const r = d.registry[Number(b.dataset.i)];
    openMarkdown(`Model card · ${r.policy_version}`, r.card);
  }));
}
