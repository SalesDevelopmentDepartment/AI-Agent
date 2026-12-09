import { esc, fmtDate, rpShort } from "../core/dom.js";

const W = 640, H = 280, L = 58, R = 92, T = 22, B = 34;

function scale(values, n) {
  let lo = Math.min(0, ...values), hi = Math.max(0, ...values);
  if (hi === lo) { hi += 1; lo -= 1; }
  const pad = (hi - lo) * 0.08;
  lo -= pad; hi += pad;
  const X = (i) => L + (n <= 1 ? (W - L - R) / 2 : (i / (n - 1)) * (W - L - R));
  const Y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  return { lo, hi, pad, X, Y };
}

const line = (arr, X, Y) => arr.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(p.v).toFixed(1)}`).join("");

function axes(s, pts, n) {
  const ticks = [s.lo + s.pad, (s.lo + s.hi) / 2, s.hi - s.pad];
  const xt = [0, Math.floor((n - 1) / 2), n - 1].filter((v, i, a) => a.indexOf(v) === i);
  return `${ticks.map((t) => `<line class="gl" x1="${L}" x2="${W - R}" y1="${s.Y(t)}" y2="${s.Y(t)}"/>
      <text class="ax" x="${L - 10}" y="${s.Y(t) + 4}" text-anchor="end">${esc(rpShort(t))}</text>`).join("")}
    ${xt.map((i) => `<text class="ax" x="${s.X(i)}" y="${H - 10}" text-anchor="${i === 0 ? "start" : i === n - 1 ? "end" : "middle"}">${esc(fmtDate(pts[i].d))}</text>`).join("")}`;
}

function projection(s, pts, split) {
  if (!split) return "";
  const i = pts.findIndex((p) => p.d > split);
  if (i <= 0) return "";
  const x = s.X(i - 0.5);
  return `<rect class="proj" x="${x}" y="${T}" width="${W - R - x}" height="${H - T - B}"/>
    <text class="ax strong" x="${x + 8}" y="${T + 14}">Proyeksi</text>${x - L > 90 ? `<text class="ax" x="${x - 8}" y="${T + 14}" text-anchor="end">Data nyata</text>` : ""}`;
}

export function cumulative(series, opts = {}) {
  const pts = series.main || [];
  if (!pts.length) return `<div class="empty">Belum ada data.</div>`;
  const low = series.low || [], high = series.high || [];
  const n = pts.length;
  const s = scale([...pts, ...low, ...high].map((p) => p.v), n);
  const { X, Y } = s;
  const band = low.length === n && high.length === n
    ? `<path class="band" d="${line(high, X, Y)}${low.slice().reverse().map((p, k) => `L${X(n - 1 - k).toFixed(1)},${Y(p.v).toFixed(1)}`).join("")}Z"/>` : "";
  const area = `<path class="area" d="${line(pts, X, Y)}L${X(n - 1).toFixed(1)},${Y(0).toFixed(1)}L${X(0).toFixed(1)},${Y(0).toFixed(1)}Z"/>`;
  const last = pts[n - 1];
  const data = esc(JSON.stringify(pts.map((p, i) => ({ d: p.d, v: p.v, lo: low[i]?.v, hi: high[i]?.v }))));
  return `<div class="sim-chart rk-chart" data-line="${data}" data-x0="${L}" data-x1="${W - R}" data-w="${W}">
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.label || "")}">
      ${projection(s, pts, opts.split)}${axes(s, pts, n)}
      <line class="zl" x1="${L}" x2="${W - R}" y1="${Y(0)}" y2="${Y(0)}"/>
      <text class="ax" x="${L + 6}" y="${Y(0) - 7}">Tanpa mesin</text>
      ${band}${area}
      <path class="ln draw" pathLength="1" d="${line(pts, X, Y)}"/>
      <g class="end"><circle class="halo" cx="${X(n - 1)}" cy="${Y(last.v)}" r="9"/><circle class="dot" cx="${X(n - 1)}" cy="${Y(last.v)}" r="4.5"/>
        <text class="val" x="${X(n - 1) + 12}" y="${Y(last.v) - 3}">${esc(rpShort(last.v))}</text>
        <text class="ax" x="${X(n - 1) + 12}" y="${Y(last.v) + 12}">${esc(opts.mainLabel || "Mesin")}</text></g>
      <line class="cross" x1="0" x2="0" y1="${T}" y2="${H - B}" visibility="hidden"/>
      <rect class="hit" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent"/>
    </svg><div class="tipbox"></div></div>
    ${band ? `<div class="rk-legend"><span><i class="ln"></i>${esc(opts.mainLabel || "Mesin")}</span><span><i class="band"></i>${esc(opts.bandLabel || "Rentang skenario")}</span></div>` : ""}`;
}

export function multiLine(all, chosen) {
  const n = Math.max(0, ...all.map((s) => s.points.length));
  const list = all.filter((s) => s.points.length === n);
  if (n < 2) return `<div class="empty">Belum ada data.</div>`;
  const s = scale(list.flatMap((x) => x.points.map((p) => p.v)), n);
  const ref = list.find((x) => x.points.length === n).points;
  const order = list.slice().sort((a, b) => (a.name === chosen) - (b.name === chosen));
  return `<div class="rk-chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Margin bersih kumulatif per skenario">
    ${axes(s, ref, n)}<line class="zl" x1="${L}" x2="${W - R}" y1="${s.Y(0)}" y2="${s.Y(0)}"/>
    ${order.map((x) => { const k = x.points.length - 1, on = x.name === chosen;
      return `<path class="ln ${on ? "draw" : "alt"}" pathLength="1" d="${line(x.points, s.X, s.Y)}"/>
        <circle class="${on ? "dot" : "dot alt"}" cx="${s.X(k)}" cy="${s.Y(x.points[k].v)}" r="${on ? 4.5 : 3}"/>
        <text class="${on ? "val" : "ax"}" x="${s.X(k) + 10}" y="${s.Y(x.points[k].v) + 4}">${esc(x.label)}</text>`; }).join("")}
  </svg></div>`;
}

export function bindCharts(root) {
  root.querySelectorAll(".sim-chart[data-line]").forEach((box) => {
    const pts = JSON.parse(box.dataset.line);
    const svg = box.querySelector("svg"), hit = svg.querySelector(".hit"), cross = svg.querySelector(".cross");
    const tipbox = box.querySelector(".tipbox");
    const x0 = Number(box.dataset.x0), x1 = Number(box.dataset.x1), w = Number(box.dataset.w);
    const show = (ev) => {
      const r = svg.getBoundingClientRect();
      const sx = ((ev.clientX - r.left) / r.width) * w;
      const i = Math.max(0, Math.min(pts.length - 1, Math.round(((sx - x0) / (x1 - x0)) * (pts.length - 1))));
      const p = pts[i];
      const xi = pts.length === 1 ? (x0 + x1) / 2 : x0 + (i / (pts.length - 1)) * (x1 - x0);
      cross.setAttribute("x1", xi); cross.setAttribute("x2", xi); cross.setAttribute("visibility", "visible");
      const range = p.lo !== undefined && p.hi !== undefined ? `<br>Rentang ${esc(rpShort(p.lo))} s.d. ${esc(rpShort(p.hi))}` : "";
      tipbox.innerHTML = `${esc(fmtDate(p.d))}<br><b>${esc(rpShort(p.v))}</b>${range}`;
      tipbox.style.display = "block";
      tipbox.style.left = `${(xi / w) * r.width}px`;
      tipbox.style.top = `${ev.clientY - r.top}px`;
    };
    hit.addEventListener("mousemove", show);
    hit.addEventListener("mouseleave", () => { tipbox.style.display = "none"; cross.setAttribute("visibility", "hidden"); });
  });
}

export function hbars(rows, opts = {}) {
  if (!rows.length) return `<div class="empty">Belum ada data.</div>`;
  const vals = rows.map((r) => r.v);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const span = hi - lo || 1;
  const z = (-lo / span) * 100;
  return `<div class="rk-bars">${rows.map((r, i) => {
    const w = (Math.abs(r.v) / span) * 100;
    const left = r.v >= 0 ? z : z - w;
    return `<div class="hbar ${r.hl ? "hl" : ""}" title="${esc(r.label)}: ${esc(rpShort(r.v))}" style="--i:${i}">
      <div class="lb">${r.code ? `<span class="rk-code">${esc(r.code)}</span>` : ""}<span>${esc(r.label)}</span></div>
      <div class="trk"><div class="zero" style="left:${z}%"></div><div class="fill ${r.v < 0 ? "neg" : ""}" style="left:${left}%;width:${Math.max(w, 0.6)}%"></div></div>
      <div class="v ${r.v < 0 ? "neg" : ""}">${esc(opts.fmt ? opts.fmt(r.v) : rpShort(r.v))}</div></div>`;
  }).join("")}</div>`;
}

export function ring(value, label) {
  const v = value === null || value === undefined ? 0 : Math.max(0, Math.min(1, value));
  return `<svg class="rk-ring" viewBox="0 0 44 44" aria-hidden="true"><circle class="bg" cx="22" cy="22" r="18"/>
    <circle class="fg" cx="22" cy="22" r="18" pathLength="100" style="--v:${(v * 100).toFixed(1)}"/></svg><span class="sr-only">${esc(label)}</span>`;
}

export function ciRow(r, lo, hi) {
  const span = hi - lo || 1;
  const X = (v) => Math.max(0, Math.min(100, ((v - lo) / span) * 100));
  const rng = r.ci_low !== null && r.ci_high !== null ? `<div class="rng" style="left:${X(r.ci_low)}%;width:${X(r.ci_high) - X(r.ci_low)}%"></div>` : "";
  const tru = r.true !== null && r.true !== undefined ? `<div class="tru" style="left:${X(r.true)}%" title="Aktual ${esc(rpShort(r.true))}"></div>` : "";
  return `<div class="ci"><div class="zero" style="left:${X(0)}%"></div>${rng}<div class="est" style="left:${X(r.measured)}%" title="Estimasi ${esc(rpShort(r.measured))}"></div>${tru}</div>`;
}
