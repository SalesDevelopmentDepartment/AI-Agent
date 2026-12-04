import { esc, fmtDate, rpShort } from "../core/dom.js";

const W = 620, H = 270, L = 64, R = 84, T = 18, B = 34;

export function cumulative(series, opts = {}) {
  const pts = series.main || [];
  if (!pts.length) return `<div class="empty">Belum ada data.</div>`;
  const low = series.low || [], high = series.high || [];
  const all = [...pts, ...low, ...high].map((p) => p.v).concat([0]);
  let lo = Math.min(...all), hi = Math.max(...all);
  if (hi === lo) { hi += 1; lo -= 1; }
  const pad = (hi - lo) * 0.08;
  lo -= pad; hi += pad;
  const n = pts.length;
  const X = (i) => L + (n === 1 ? (W - L - R) / 2 : (i / (n - 1)) * (W - L - R));
  const Y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const path = (arr) => arr.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(p.v).toFixed(1)}`).join("");
  const band = low.length === n && high.length === n
    ? `<path d="${path(high)}${low.slice().reverse().map((p, k) => `L${X(n - 1 - k).toFixed(1)},${Y(p.v).toFixed(1)}`).join("")}Z" fill="var(--brand)" opacity=".13"/>` : "";
  const ticks = [lo + pad, (lo + hi) / 2, hi - pad];
  const xt = [0, Math.floor((n - 1) / 2), n - 1].filter((v, i, a) => a.indexOf(v) === i);
  const last = pts[n - 1];
  const data = esc(JSON.stringify(pts.map((p, i) => ({ d: p.d, v: p.v, lo: low[i]?.v, hi: high[i]?.v }))));
  return `<div class="sim-chart" data-line="${data}" data-x0="${L}" data-x1="${W - R}" data-w="${W}">
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.label || "")}">
      ${ticks.map((t) => `<line x1="${L}" x2="${W - R}" y1="${Y(t)}" y2="${Y(t)}" stroke="var(--line)"/>
        <text x="${L - 8}" y="${Y(t) + 4}" text-anchor="end" font-size="11" fill="var(--ink-3)">${esc(rpShort(t))}</text>`).join("")}
      <line x1="${L}" x2="${W - R}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--ink-3)" stroke-dasharray="4 4"/>
      ${band}
      <text x="${L + 6}" y="${Y(0) - 6}" font-size="11" fill="var(--ink-3)">Tanpa mesin</text>
      ${opts.split ? (() => { const i = pts.findIndex((p) => p.d > opts.split); if (i <= 0) return ""; const x = X(i - 0.5);
        return `<line x1="${x}" x2="${x}" y1="${T}" y2="${H - B}" stroke="var(--line-2)"/>${x - L > 80 ? `<text x="${x - 6}" y="${T + 10}" text-anchor="end" font-size="11" fill="var(--ink-3)">Data nyata</text>` : ""}<text x="${x + 6}" y="${T + 10}" font-size="11" fill="var(--ink-3)">Proyeksi</text>`; })() : ""}
      <path d="${path(pts)}" fill="none" stroke="var(--brand)" stroke-width="2" stroke-linejoin="round"/>
      <circle cx="${X(n - 1)}" cy="${Y(last.v)}" r="4.5" fill="var(--brand)" stroke="var(--surface)" stroke-width="2"/>
      <text x="${X(n - 1) + 8}" y="${Y(last.v) - 6}" font-size="12" font-weight="650" fill="var(--ink)">${esc(rpShort(last.v))}</text>
      <text x="${X(n - 1) + 8}" y="${Y(last.v) + 9}" font-size="11" fill="var(--ink-3)">${esc(opts.mainLabel || "Mesin")}</text>
      ${xt.map((i) => `<text x="${X(i)}" y="${H - 10}" text-anchor="middle" font-size="11" fill="var(--ink-3)">${esc(fmtDate(pts[i].d))}</text>`).join("")}
      <line class="cross" x1="0" x2="0" y1="${T}" y2="${H - B}" stroke="var(--ink-3)" visibility="hidden"/>
      <rect class="hit" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent"/>
    </svg><div class="tipbox"></div></div>
    ${band ? `<div class="legend mt"><span><i style="background:var(--brand)"></i>${esc(opts.mainLabel || "Mesin")}</span><span><i style="background:var(--brand);opacity:.2"></i>${esc(opts.bandLabel || "Rentang skenario")}</span></div>` : ""}`;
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
  return `<div>${rows.map((r) => {
    const w = (Math.abs(r.v) / span) * 100;
    const left = r.v >= 0 ? z : z - w;
    return `<div class="hbar ${r.hl ? "hl" : ""}" title="${esc(r.label)}: ${esc(rpShort(r.v))}">
      <div class="small" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(r.label)}</div>
      <div class="trk"><div class="zero" style="left:${z}%"></div><div class="fill ${r.v < 0 ? "neg" : ""}" style="left:${left}%;width:${Math.max(w, 0.6)}%"></div></div>
      <div class="v">${esc(opts.fmt ? opts.fmt(r.v) : rpShort(r.v))}</div></div>`;
  }).join("")}</div>`;
}

export function ciRow(r, lo, hi) {
  const span = hi - lo || 1;
  const X = (v) => Math.max(0, Math.min(100, ((v - lo) / span) * 100));
  const rng = r.ci_low !== null && r.ci_high !== null ? `<div class="rng" style="left:${X(r.ci_low)}%;width:${X(r.ci_high) - X(r.ci_low)}%"></div>` : "";
  const tru = r.true !== null && r.true !== undefined ? `<div class="tru" style="left:${X(r.true)}%" title="Sebenarnya ${esc(rpShort(r.true))}"></div>` : "";
  return `<div class="ci"><div class="zero" style="left:${X(0)}%"></div>${rng}<div class="est" style="left:${X(r.measured)}%" title="Diukur mesin ${esc(rpShort(r.measured))}"></div>${tru}</div>`;
}
