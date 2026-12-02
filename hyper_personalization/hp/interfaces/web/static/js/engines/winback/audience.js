import { esc, num, pct, rpShort } from "../../core/dom.js";
import { insight, kpi, pageHead, table, tip } from "../../core/ui.js";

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
    { label: "Mulai menjauh", num: true, render: (b) => num(b.eligible) },
    { label: "", render: (b) => `<div style="display:flex;gap:2px;height:10px;min-width:80px"><div style="width:${(100 * b.target) / max}%;background:var(--brand);border-radius:3px"></div><div style="width:${(100 * (b.eligible - b.target)) / max}%;background:var(--ink-4);opacity:.6;border-radius:3px"></div></div>` },
    { label: "Target", num: true, render: (b) => num(b.target) },
  ]) + `<div class="legend mt"><span><i style="background:var(--brand)"></i>Target prioritas</span><span><i style="background:var(--ink-4);opacity:.6"></i>Mulai menjauh, bukan target</span></div>`;
}

export async function render(root, ctx) {
  const a = await ctx.store.get("audience");
  const t = a.targeting, g = t.overdue_gain, q = t.overdue_quantiles || [];
  const f = Object.fromEntries(a.funnel.map((x) => [x.step, x.count]));
  const eligible = f["Mulai menjauh (eligible)"], target = f["Terpilih targeting (S=1)"];
  const drops = a.funnel.filter((x) => x.count < 0).sort((x, y) => x.count - y.count);
  root.innerHTML = `${pageHead("Siapa yang mulai menjauh dan layak dicoba dikembalikan?", "Dari seluruh member sampai kelompok target win-back")}
    <div class="row cols-3">
      ${kpi("Populasi kanal", num(a.funnel[0].count), "member app aktif")}
      ${kpi("Mulai menjauh", num(eligible), pct(eligible / (a.funnel[0].count || 1), 1) + " dari populasi", "", true)}
      ${kpi("Target prioritas", num(target), pct(t.top_share, 0) + " skor tertinggi", "", true)}
    </div>
    <div class="row cols-2 mt">
      <div class="card"><div class="card-h"><h3>Corong audiens</h3>${tip("Aturan dicek berurutan. Setiap member gugur di aturan pertama yang tidak terpenuhi.")}</div>${funnel(a.funnel)}</div>
      <div class="card"><div class="card-h"><h3>Berapa lama sejak kunjungan terakhir</h3><span class="sub">member yang mulai menjauh</span></div>${recency(a.recency)}</div>
    </div>
    <div class="card mt"><div class="card-h"><h3>Bagaimana target dipilih</h3>${tip("Targeting adalah hipotesis yang diuji eksperimen. Pembanding non-target menunjukkan apakah pemilihan ini lebih baik dari acak.")}</div>
      <div class="row cols-2" style="gap:12px">
        <div><div class="small muted">Keterlambatan</div><div style="font-weight:600">Hari sejak kunjungan terakhir ÷ jarak kunjungan khas</div>
          <div class="small muted">Jarak kunjungan khas = median jarak antarhari belanja member, ditarik ke median populasi bila riwayatnya pendek. Bobot naik dari ${num(g.ramp_start, 1)}× sampai penuh di ${num(g.full_from, 1)}–${num(g.full_to, 1)}×, lalu turun karena member yang terlalu lama hilang kecil peluang kembalinya.</div></div>
        <div><div class="small muted">Nilai</div><div style="font-weight:600">Kontribusi 12 bulan</div>
          <div class="small muted">Member bernilai tinggi diprioritaskan. Median target ${esc(rpShort(t.value_target))}, non-target ${esc(rpShort(t.value_other))}.</div></div>
      </div>
      <div class="formula mt">skor = bobot keterlambatan × bobot nilai
target (S=1) = ${pct(t.top_share, 0)} skor tertinggi
keterlambatan target: kuartil ${q.map((x) => num(x, 1) + "×").join(" · ")}
jendela pengukuran = 14 hari voucher + ${num(t.derived_post_days)} hari sesudahnya</div>
      <p class="small muted">Versi kebijakan <code>${esc(t.policy_version)}</code> dikunci sebelum eksperimen.</p></div>
    <div class="mt">${insight("Insight audiens", [`${num(eligible)} member mulai menjauh, dan ${num(target)} diprioritaskan sebagai target.`
      + (drops.length ? ` Penyusutan terbesar berasal dari <b>${esc(drops[0].step.replace("Gugur: ", "").toLowerCase())}</b> (${num(-drops[0].count)} member).` : "")])}</div>`;
}
