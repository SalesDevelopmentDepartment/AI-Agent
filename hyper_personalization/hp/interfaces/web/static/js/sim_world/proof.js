import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card } from "../core/ui.js";
import { icon } from "../core/icons.js";
import { ciRow, ring } from "./charts.js";
import { stat } from "./summary.js";

const DECISION = { SCALE_UP_CONTROLLED: ["Diperluas", "pos"], STOP_EARLY_EFFICACY: ["Efektif", "pos"], STOP_NEGLIGIBLE: ["Tidak signifikan", "idle"],
  STOP_NEGATIVE: ["Merugi", "neg"], STOP_EARLY_HARM: ["Dihentikan dini", "neg"], CONTINUE_TO_NEXT_STAGE: ["Lanjut gelombang 2", "info"],
  UNDERPOWERED: ["Data kurang", "warn"], STOP_IMMATERIAL: ["Efektif, di bawah ambang", "idle"], REDESIGN_BELOW_HURDLE: ["Rancang ulang", "warn"] };

const covered = (r) => r.ci_low !== null && r.ci_high !== null && r.true >= r.ci_low && r.true <= r.ci_high;

function row(r, lo, hi, i) {
  const [label, tone] = DECISION[r.decision] || [r.decision, "idle"];
  const hit = covered(r);
  return `<div class="ev-r" style="--i:${i}">
    <div class="who"><span class="rk-code">${esc(r.program)}</span><div><b title="${esc(r.experiment_id)}">${esc(String(r.experiment_id).replace(/^PEPITO-/, ""))}</b><small>${esc(fmtDate(r.date))} · gelombang ${num(r.stage)}</small></div></div>
    <div class="viz">${ciRow(r, lo, hi)}</div>
    <div class="nums"><span>${esc(rpShort(r.measured))}</span><span class="${r.true < 0 ? "rk-neg" : ""}">${esc(rpShort(r.true))}</span></div>
    <div class="hit ${hit ? "y" : "n"}" title="${hit ? "Aktual di dalam CI" : "Aktual di luar CI"}">${icon(hit ? "check" : "x")}</div>
    <div><span class="rk-chip ${tone}">${esc(label)}</span></div></div>`;
}

export async function render(root, ctx) {
  const m = ctx.world.measured;
  const rows = (m.evaluations || []).filter((r) => r.true !== null);
  const vals = rows.flatMap((r) => [r.ci_low, r.ci_high, r.true, r.measured]).filter((v) => v !== null && v !== undefined);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const judged = (m.decisions || []).filter((d) => d.correct !== null);
  const list = rows.length ? `<div class="rk-legend"><span><i class="ci-r"></i>Rentang CI 95%</span><span><i class="ci-e"></i>Estimasi mesin</span><span><i class="ci-t"></i>Aktual simulasi</span><span><i class="ci-z"></i>Nol</span></div>
    <div class="rk-evals"><div class="ev-r hd"><div>Uji</div><div>CI vs aktual</div><div class="nums"><span>Estimasi</span><span>Aktual</span></div><div>CI</div><div>Keputusan</div></div>
      ${rows.map((r, i) => row(r, lo, hi, i)).join("")}</div>
    <p class="rk-foot">Per member prioritas, setelah biaya diskon</p>` : `<div class="empty">Belum ada evaluasi</div>`;
  root.innerHTML = `<div class="rk-stats three">
      <div class="rk-stat ringed">${ring(m.coverage, "Cakupan CI")}<div><span>Cakupan CI</span><b>${m.coverage === null ? "—" : pct(m.coverage, 0)}</b><small>Target 95% · ${num(rows.length)} evaluasi</small></div></div>
      <div class="rk-stat ringed">${ring(m.accuracy, "Keputusan tepat")}<div><span>Keputusan tepat</span><b>${m.accuracy === null ? "—" : pct(m.accuracy, 0)}</b><small>${num(judged.length)} keputusan dinilai</small></div></div>
      ${stat("Evaluasi", num((m.evaluations || []).length), "Gelombang 1 dan 2")}
    </div>
    ${card("Evaluasi", list, { cls: "mt", sub: `${num(rows.filter(covered).length)} dari ${num(rows.length)} aktual di dalam CI` })}`;
}
