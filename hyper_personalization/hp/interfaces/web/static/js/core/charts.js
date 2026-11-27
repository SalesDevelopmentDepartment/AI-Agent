import { esc, num } from "./dom.js";
import { icon } from "./icons.js";
import { tip } from "./ui.js";

export function flowDiagram(nodes, opts = {}) {
  const st = { pos: "check", neg: "x", warn: "clock", idle: "clock" };
  return `<div class="flow ${opts.planned ? "planned" : ""}">${nodes.map((n, i) => `
    ${i ? `<div class="arrow">${icon("chevron")}</div>` : ""}
    <div class="node ${n.tone || "idle"}" data-go="${esc(n.go || "")}">
      <div class="st">${icon(st[n.tone] || "clock")}</div>
      <div class="nm">${esc(n.name)}${n.help ? tip(n.help) : ""}</div>
      ${n.value !== undefined ? `<div class="val">${n.value}</div>` : ""}
      <div class="ds">${n.desc || ""}</div>
    </div>`).join("")}</div>`;
}

export function pairedBars(rows, opts) {
  const max = Math.max(1, ...rows.flatMap((r) => [r.a || 0, r.b || 0]));
  const w = 100;
  return `<div class="stack">${rows.map((r) => `
    <div style="display:grid;grid-template-columns:190px minmax(0,1fr) 90px;gap:12px;align-items:center;cursor:pointer" data-i="${r.i}">
      <div class="small" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(r.label)}</div>
      <div style="position:relative;height:22px">
        <div style="position:absolute;top:2px;height:8px;left:0;width:${(w * (r.b || 0)) / max}%;background:var(--ink-4);border-radius:4px;opacity:.55"></div>
        <div style="position:absolute;top:12px;height:8px;left:0;width:${(w * (r.a || 0)) / max}%;background:${r.ok ? "var(--pos)" : "var(--brand)"};border-radius:4px"></div>
      </div>
      <div class="small num" style="text-align:right;font-variant-numeric:tabular-nums">${r.ratio === null || r.ratio === undefined ? "—" : num(r.ratio, 2) + "×"}</div>
    </div>`).join("")}
    <div class="legend mt"><span><i style="background:var(--ink-4);opacity:.55"></i>${esc(opts.bLabel)}</span>
      <span><i style="background:var(--brand)"></i>${esc(opts.aLabel)}</span><span><i style="background:var(--pos)"></i>${esc(opts.okLabel)}</span></div></div>`;
}

export function sensitivityChart(points, current, threshold, opts = {}) {
  const W = 520, H = 220, L = 36, R = 14, T = 18, B = 40;
  const xs = points.map((p) => p.x), ymax = Math.max(1, ...points.map((p) => p.y));
  const X = (x) => L + ((x - xs[0]) / (xs[xs.length - 1] - xs[0])) * (W - L - R);
  const Y = (y) => T + (1 - y / ymax) * (H - T - B);
  let d = "";
  points.forEach((p, i) => { d += (i ? `H${X(p.x).toFixed(1)}V${Y(p.y).toFixed(1)}` : `M${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`); });
  const area = d + `V${Y(0)}H${X(xs[0])}Z`;
  const ticks = [0, 0.25, 0.5, 0.75, 1, 1.25, 1.5].filter((t) => t >= xs[0] && t <= xs[xs.length - 1]);
  const yt = [...new Set([0, Math.round(ymax / 2), ymax])];
  const cy = points.reduce((a, p) => (p.x <= current ? p.y : a), points[0].y);
  return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:640px;height:auto;display:block;margin:0 auto" role="img">
    ${yt.map((t) => `<line x1="${L}" x2="${W - R}" y1="${Y(t)}" y2="${Y(t)}" stroke="var(--line)"/><text x="${L - 8}" y="${Y(t) + 4}" text-anchor="end" font-size="11" fill="var(--ink-3)">${t}</text>`).join("")}
    ${ticks.map((t) => `<text x="${X(t)}" y="${H - B + 16}" text-anchor="middle" font-size="11" fill="var(--ink-3)">${Math.round(t * 100)}%</text>`).join("")}
    <path d="${area}" fill="var(--brand)" opacity=".1"/><path d="${d}" fill="none" stroke="var(--brand)" stroke-width="2.4"/>
    ${threshold !== null && threshold !== undefined ? `<line x1="${X(threshold)}" x2="${X(threshold)}" y1="${T}" y2="${H - B}" stroke="var(--gold)" stroke-dasharray="4 4"/>
      <text x="${X(threshold) + 6}" y="${T + 10}" font-size="11" fill="var(--gold)">${esc(opts.thresholdLabel || "")}</text>` : ""}
    <line x1="${X(current)}" x2="${X(current)}" y1="${T}" y2="${H - B}" stroke="var(--ink)" stroke-width="1.5"/>
    <circle cx="${X(current)}" cy="${Y(cy)}" r="5" fill="var(--surface)" stroke="var(--ink)" stroke-width="2"/>
    <text x="${X(current) + 8}" y="${Y(cy) - 8}" font-size="11.5" font-weight="600" fill="var(--ink)">${esc(opts.currentLabel || "")}</text>
    <text x="${(L + W - R) / 2}" y="${H - 3}" text-anchor="middle" font-size="11" fill="var(--ink-3)">${esc(opts.xLabel || "")}</text>
  </svg>`;
}

export function gainCurve() {
  const W = 420, H = 150, L = 30, R = 10, T = 12, B = 28;
  const g = (r) => (r < 0.8 ? 0 : r < 2 ? (r - 0.8) / 1.2 : r <= 4 ? 1 : Math.exp(-(r - 4) / 4));
  const X = (r) => L + (r / 8) * (W - L - R), Y = (v) => T + (1 - v) * (H - T - B);
  let d = "";
  for (let r = 0; r <= 8.001; r += 0.05) d += (r ? "L" : "M") + X(r).toFixed(1) + "," + Y(g(r)).toFixed(1);
  return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:480px;height:auto;display:block;margin:0 auto">
    <rect x="${X(2)}" y="${T}" width="${X(4) - X(2)}" height="${H - T - B}" fill="var(--pos)" opacity=".08"/>
    <line x1="${L}" x2="${W - R}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--line-2)"/>
    <path d="${d}" fill="none" stroke="var(--brand)" stroke-width="2.4"/>
    ${[0, 1, 2, 4, 6, 8].map((t) => `<text x="${X(t)}" y="${H - 10}" text-anchor="middle" font-size="10.5" fill="var(--ink-3)">${t}×</text>`).join("")}
    <text x="${X(3)}" y="${T + 14}" text-anchor="middle" font-size="10.5" fill="var(--pos)">paling diprioritaskan</text>
  </svg>`;
}
