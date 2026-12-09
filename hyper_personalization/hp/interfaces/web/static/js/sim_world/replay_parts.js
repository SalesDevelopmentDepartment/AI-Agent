import { esc, fmtDate, num, rpShort } from "../core/dom.js";
import { table } from "../core/ui.js";
import { nameOf } from "./summary.js";

export const PLAY = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/></svg>`;
export const PAUSE = `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="5.5" width="3.6" height="13" rx="1.2" fill="currentColor"/><rect x="13.4" y="5.5" width="3.6" height="13" rx="1.2" fill="currentColor"/></svg>`;
const RANK = { bad: 4, warn: 3, good: 2, info: 1 };

export const isProj = (w, i) => !!(w.projection && w.timeline[i].date > w.projection.data_end);
export const visible = (w) => w.events.filter((e) => e.tone !== "muted");

export function marks(w) {
  const n = w.timeline.length, at = {};
  visible(w).forEach((e) => {
    let i = w.timeline.findIndex((d) => d.date >= e.date);
    if (i < 0) i = n - 1;
    if (!at[i] || (RANK[e.tone] || 0) > (RANK[at[i]] || 0)) at[i] = e.tone;
  });
  const pos = (i) => (n > 1 ? (100 * i) / (n - 1) : 50);
  const split = w.projection ? w.timeline.findIndex((d) => d.date > w.projection.data_end) : -1;
  return `${split > 0 ? `<div class="split" style="left:${pos(split - 0.5)}%"><span>Proyeksi</span></div>` : ""}
    ${Object.entries(at).map(([i, t]) => `<i class="mk ${esc(t)}" style="left:${pos(Number(i))}%"></i>`).join("")}`;
}

const NODES = [["data", "Data"], ["mesin", "Mesin"], ["app", "App"], ["member", "Member"], ["pos", "POS"], ["hasil", "Hasil"]];

export function pipeShell() {
  return `<div class="rk-pipe">${NODES.map(([k, l], i) => `${i ? `<div class="cn" aria-hidden="true"><i></i><i></i><i></i></div>` : ""}
    <div class="nd" data-k="${k}"><span class="k">${esc(l)}</span><b class="n">—</b><small class="d"></small><span class="src"><i></i><em></em></span></div>`).join("")}</div>`;
}

export function pipeValues(w, i) {
  const day = w.timeline[i], t = day.total;
  const prev = i > 0 ? w.timeline[i - 1].date : "0000";
  const decided = visible(w).filter((e) => e.date > prev && e.date <= day.date).length;
  const proj = isProj(w, i);
  return {
    data: { text: proj ? "Proyeksi" : "Transaksi", d: proj ? `Nyata s.d. ${fmtDate(w.projection.data_end)}` : `s.d. ${fmtDate(day.date)}`, real: !proj },
    mesin: { v: decided, f: num, d: "Keputusan minggu ini", real: true },
    app: { v: t.delivered, f: num, d: `Terkirim · ${num(t.viewed)} dilihat`, real: false },
    member: { v: t.incremental, f: num, d: `Inkremental · ${num(t.subsidized)} non-inkremental`, real: false },
    pos: { v: t.cost_rp, f: rpShort, d: `Biaya · ${num(t.redeemed)} ditukar`, real: false },
    hasil: { v: t.true_net_rp, f: rpShort, d: "Margin bersih kumulatif", real: true },
  };
}

const CW = 640, CH = 150, CL = 8, CR = 8, CT = 18, CB = 22;

export function progressShell(w) {
  const pts = w.timeline.map((d) => d.total.true_net_rp);
  const n = pts.length;
  let lo = Math.min(0, ...pts), hi = Math.max(0, ...pts);
  if (hi === lo) hi += 1;
  const X = (i) => CL + (n > 1 ? (i / (n - 1)) * (CW - CL - CR) : (CW - CL - CR) / 2);
  const Y = (v) => CT + (1 - (v - lo) / (hi - lo)) * (CH - CT - CB);
  const d = pts.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join("");
  const area = `${d}L${X(n - 1).toFixed(1)},${Y(0).toFixed(1)}L${X(0).toFixed(1)},${Y(0).toFixed(1)}Z`;
  const geo = esc(JSON.stringify(pts.map((v, i) => [X(i), Y(v)])));
  return `<div class="rk-prog" data-geo="${geo}"><div class="pw"><svg viewBox="0 0 ${CW} ${CH}" preserveAspectRatio="none" role="img" aria-label="Margin bersih kumulatif sampai tanggal terpilih">
      <defs><clipPath id="rk-clip"><rect class="clip" x="0" y="0" width="0" height="${CH}"/></clipPath></defs>
      <line class="zl" x1="${CL}" x2="${CW - CR}" y1="${Y(0)}" y2="${Y(0)}"/>
      <path class="ghost" d="${d}"/>
      <g clip-path="url(#rk-clip)"><path class="area" d="${area}"/><path class="ln" d="${d}"/></g>
      <line class="cur" x1="0" x2="0" y1="${CT - 8}" y2="${CH - CB}"/>
    </svg><span class="pt"></span><span class="pv"></span></div>
    <div class="rk-prog-x"><span>${esc(fmtDate(w.timeline[0].date))}</span><span>${esc(fmtDate(w.timeline[n - 1].date))}</span></div></div>`;
}

export function events(w, i) {
  const day = w.timeline[i];
  const prev = i > 0 ? w.timeline[i - 1].date : "0000";
  const list = visible(w).filter((e) => e.date <= day.date).slice(-40).reverse();
  if (!list.length) return `<div class="empty">Belum ada aktivitas</div>`;
  return `<ol class="rk-log">${list.map((e) => `<li class="${esc(e.tone)} ${e.date > prev ? "new" : ""}"><i></i>
    <div><span class="m"><span class="rk-code">${esc(e.program)}</span>${esc(fmtDate(e.date))}</span><p>${esc(e.text)}</p></div></li>`).join("")}</ol>`;
}

export function programs(w, i) {
  const rows = Object.entries(w.timeline[i].programs).map(([code, m]) => ({ code, ...m }));
  if (!rows.length) return `<div class="empty">Belum ada penawaran</div>`;
  const rate = (a, b) => (b ? `<span class="rk-rate"><i style="width:${Math.min(100, (100 * a) / b).toFixed(1)}%"></i></span>` : "");
  return table(rows, [
    { label: "Mesin", render: (r) => `<span class="rk-who"><span class="rk-code">${esc(r.code)}</span>${esc(nameOf(w, r.code))}</span>` },
    { label: "Penawaran", num: true, render: (r) => num(r.vouchers) },
    { label: "Dilihat", num: true, render: (r) => `${rate(r.viewed, r.vouchers)}${num(r.viewed)}` },
    { label: "Ditukar", num: true, render: (r) => `${rate(r.redeemed, r.viewed)}${num(r.redeemed)}` },
    { label: "Inkremental", num: true, render: (r) => num(r.incremental) },
    { label: "Biaya", num: true, render: (r) => esc(rpShort(r.cost_rp)) },
    { label: "Margin bersih", num: true, render: (r) => `<b class="${r.true_net_rp < 0 ? "rk-neg" : "rk-pos"}">${esc(rpShort(r.true_net_rp))}</b>` },
  ]);
}
