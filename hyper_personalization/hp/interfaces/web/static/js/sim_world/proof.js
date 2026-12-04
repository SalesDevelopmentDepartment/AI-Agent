import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, insight, kpi, pageHead, pill } from "../core/ui.js";
import { ciRow } from "./charts.js";

const DECISION = { SCALE_UP_CONTROLLED: "Diperbesar", STOP_EARLY_EFFICACY: "Terbukti lebih awal", STOP_NEGLIGIBLE: "Dihentikan · efek kecil",
  STOP_NEGATIVE: "Dihentikan · merugikan", STOP_EARLY_HARM: "Dihentikan · merugikan", CONTINUE_TO_NEXT_STAGE: "Lanjut tahap 2",
  UNDERPOWERED: "Data belum cukup" };

export async function render(root, ctx) {
  const m = ctx.world.measured;
  const rows = (m.evaluations || []).filter((r) => r.true !== null);
  const vals = rows.flatMap((r) => [r.ci_low, r.ci_high, r.true, r.measured]).filter((v) => v !== null && v !== undefined);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const judged = (m.decisions || []).filter((d) => d.correct !== null);
  root.innerHTML = `${pageHead("Apakah cara ukur mesin bisa dipercaya?", "Efek yang diukur mesin dibanding efek sebenarnya")}
    ${insight("Kenapa halaman ini penting", ["Di dunia simulasi kita tahu efek sebenarnya dari setiap penawaran, sedangkan mesin tidak pernah melihatnya. Mesin hanya mengukur dari selisih belanja kelompok penerima dan kelompok kontrol, persis seperti nanti di dunia nyata.",
      "Bila efek sebenarnya hampir selalu jatuh di dalam rentang ukur mesin, dan keputusan mesin sejalan dengan efek sebenarnya, maka angka mesin dapat dipercaya ketika sudah tersambung ke App dan POS."])}
    <div class="row cols-3 mt">
      ${kpi("Rentang ukur memuat kebenaran", m.coverage === null ? "—" : pct(m.coverage, 0), `${num(rows.length)} evaluasi`, "Target sekitar 95%. Jauh di bawah itu berarti mesin terlalu yakin.", true)}
      ${kpi("Keputusan sejalan kebenaran", m.accuracy === null ? "—" : pct(m.accuracy, 0), `${num(judged.length)} keputusan akhir`, "Diperbesar dinilai benar bila efek sebenarnya di atas nol. Dihentikan karena efek kecil dinilai benar bila efek sebenarnya di bawah efek minimum yang berarti (MDE rencana uji). Dihentikan karena merugikan dinilai benar bila efek sebenarnya tidak positif.")}
      ${kpi("Evaluasi tercatat", num((m.evaluations || []).length), "Tahap 1 dan tahap 2")}
    </div>
    ${card("Setiap evaluasi", rows.length ? `<div class="legend" style="margin-bottom:10px"><span><i style="background:var(--ink-4);opacity:.6"></i>Rentang ukur mesin</span><span><i style="background:var(--surface);border:2px solid var(--ink-2);border-radius:50%"></i>Diukur mesin</span><span><i style="background:var(--brand)"></i>Sebenarnya</span></div>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Eksperimen</th><th>Tahap</th><th style="width:38%">Rentang ukur vs sebenarnya</th><th class="num">Diukur</th><th class="num">Sebenarnya</th><th>Keputusan</th></tr></thead><tbody>
      ${rows.map((r) => `<tr><td><b>${esc(r.program)}</b> <span class="small muted">${esc(r.experiment_id)}</span><div class="small muted">${esc(fmtDate(r.date))}</div></td><td>${num(r.stage)}</td>
        <td>${ciRow(r, lo, hi)}</td><td class="num">${esc(rpShort(r.measured))}</td><td class="num">${esc(rpShort(r.true))}</td>
        <td>${pill(r.decision, DECISION[r.decision] || r.decision)}</td></tr>`).join("")}</tbody></table></div>
      <p class="small muted">Nilai per member prioritas yang menerima penawaran, setelah dikurangi biaya diskon.</p>` : `<div class="empty">Belum ada evaluasi yang selesai.</div>`, { cls: "mt" })}`;
}
