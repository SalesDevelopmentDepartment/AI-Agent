import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, kpi, pill } from "../core/ui.js";
import { ciRow } from "./charts.js";

const DECISION = { SCALE_UP_CONTROLLED: "Diperluas", STOP_EARLY_EFFICACY: "Efektif", STOP_NEGLIGIBLE: "Tidak signifikan",
  STOP_NEGATIVE: "Merugi", STOP_EARLY_HARM: "Dihentikan dini", CONTINUE_TO_NEXT_STAGE: "Lanjut gelombang 2",
  UNDERPOWERED: "Data kurang", STOP_IMMATERIAL: "Efektif, di bawah ambang", REDESIGN_BELOW_HURDLE: "Rancang ulang" };

export async function render(root, ctx) {
  const m = ctx.world.measured;
  const rows = (m.evaluations || []).filter((r) => r.true !== null);
  const vals = rows.flatMap((r) => [r.ci_low, r.ci_high, r.true, r.measured]).filter((v) => v !== null && v !== undefined);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const judged = (m.decisions || []).filter((d) => d.correct !== null);
  root.innerHTML = `<h2 class="page-title">Akurasi</h2>
    <div class="row cols-3">
      ${kpi("Cakupan CI", m.coverage === null ? "—" : pct(m.coverage, 0), `Target 95% · ${num(rows.length)} evaluasi`, "", true)}
      ${kpi("Keputusan tepat", m.accuracy === null ? "—" : pct(m.accuracy, 0), `${num(judged.length)} keputusan`)}
      ${kpi("Evaluasi", num((m.evaluations || []).length), "Gelombang 1 dan 2")}
    </div>
    ${card("Evaluasi", rows.length ? `<div class="legend" style="margin-bottom:10px"><span><i style="background:var(--ink-4);opacity:.6"></i>CI</span><span><i style="background:var(--surface);border:2px solid var(--ink-2);border-radius:50%"></i>Estimasi</span><span><i style="background:var(--brand)"></i>Aktual</span></div>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Uji</th><th>Gelombang</th><th style="width:38%">CI vs aktual</th><th class="num">Estimasi</th><th class="num">Aktual</th><th>Keputusan</th></tr></thead><tbody>
      ${rows.map((r) => `<tr><td><b>${esc(r.program)}</b> <span class="small muted">${esc(r.experiment_id)}</span><div class="small muted">${esc(fmtDate(r.date))}</div></td><td>${num(r.stage)}</td>
        <td>${ciRow(r, lo, hi)}</td><td class="num">${esc(rpShort(r.measured))}</td><td class="num">${esc(rpShort(r.true))}</td>
        <td>${pill(r.decision, DECISION[r.decision] || r.decision)}</td></tr>`).join("")}</tbody></table></div>
      <p class="small muted">Per member prioritas, setelah biaya diskon</p>` : `<div class="empty">Belum ada evaluasi</div>`, { cls: "mt" })}`;
}
