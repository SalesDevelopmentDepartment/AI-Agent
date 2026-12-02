import { esc, fmtDate, pct, rpShort } from "../../core/dom.js";

const svgOpen = (W, H, label) => `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:${W}px;height:auto;display:block" role="img" aria-label="${esc(label)}">`;

export function strategyBars(rows, opts = {}) {
  const W = 960, rowH = 36, L = 200, R = 96, T = 10, B = 30, H = T + B + rows.length * rowH;
  const lo = Math.min(0, ...rows.map((r) => r.p05)), hi = Math.max(0, ...rows.map((r) => r.p95));
  const span = hi - lo || 1;
  const X = (v) => L + ((v - lo) / span) * (W - L - R);
  const ticks = [lo, 0, hi].filter((v, i, a) => a.findIndex((x) => Math.abs(x - v) < span * 0.08) === i);
  return `${svgOpen(W, H, opts.label || "Hasil per strategi")}
    ${ticks.map((t) => `<line x1="${X(t)}" x2="${X(t)}" y1="${T}" y2="${H - B}" stroke="${t === 0 ? "var(--ink-3)" : "var(--line)"}" ${t === 0 ? "" : 'stroke-dasharray="3 4"'}/>
      <text x="${X(t)}" y="${H - B + 18}" text-anchor="middle" font-size="11" fill="var(--ink-3)">${esc(rpShort(t))}</text>`).join("")}
    ${rows.map((r, i) => {
      const y = T + i * rowH + rowH / 2, x0 = X(Math.min(0, r.mean)), x1 = X(Math.max(0, r.mean));
      const fill = r.key === "mesin" ? "var(--brand)" : "var(--ink-4)";
      return `<g><title>${esc(r.label)}: rata-rata ${esc(rpShort(r.mean))}, rentang 90% ${esc(rpShort(r.p05))} s.d. ${esc(rpShort(r.p95))}, peluang rugi ${esc(pct(r.prob_loss, 0))}</title>
        <rect x="0" y="${y - rowH / 2}" width="${W}" height="${rowH}" fill="transparent"/>
        <text x="${L - 12}" y="${y + 4}" text-anchor="end" font-size="12.5" fill="var(--ink)" font-weight="${r.key === "mesin" ? 650 : 400}">${esc(r.short)}</text>
        <line x1="${X(r.p05)}" x2="${X(r.p95)}" y1="${y}" y2="${y}" stroke="var(--ink-3)" stroke-width="1.5"/>
        <line x1="${X(r.p05)}" x2="${X(r.p05)}" y1="${y - 5}" y2="${y + 5}" stroke="var(--ink-3)" stroke-width="1.5"/>
        <line x1="${X(r.p95)}" x2="${X(r.p95)}" y1="${y - 5}" y2="${y + 5}" stroke="var(--ink-3)" stroke-width="1.5"/>
        <rect x="${x0}" y="${y - 7}" width="${Math.max(x1 - x0, 1.5)}" height="14" rx="4" fill="${fill}" opacity="${r.key === "mesin" ? 1 : 0.75}"/>
        <text x="${W - 4}" y="${y + 4}" text-anchor="end" font-size="12.5" fill="var(--ink)" font-variant-numeric="tabular-nums">${esc(rpShort(r.mean))}</text></g>`;
    }).join("")}
  </svg>
  <div class="legend mt"><span><i style="background:var(--brand)"></i>Mesin</span><span><i style="background:var(--ink-4)"></i>Strategi pembanding</span>
    <span><i style="background:transparent;border-top:1.5px solid var(--ink-3);border-radius:0;height:0;width:14px"></i>Rentang 90% simulasi</span></div>`;
}

const DECISION_ORDER = [
  ["SCALE_UP_CONTROLLED", "Scale-up", "var(--pos)"], ["STOP_NEGATIVE", "Stop (rugi)", "var(--neg)"],
  ["STOP_NEGLIGIBLE", "Stop (efek kecil)", "var(--idle)"], ["UNDERPOWERED", "Belum cukup bukti", "var(--warn)"],
  ["REDESIGN_BELOW_HURDLE", "Redesign", "var(--ink-4)"],
];

export function decisionBar(decisions) {
  const parts = DECISION_ORDER.filter(([k]) => decisions[k] > 0);
  return `<div style="display:flex;gap:2px;height:14px;min-width:160px">${parts.map(([k, label, c]) =>
    `<div title="${esc(label)}: ${esc(pct(decisions[k], 0))}" style="flex:${decisions[k]};background:${c};border-radius:3px"></div>`).join("")}</div>`;
}

export const decisionLegend = () => `<div class="legend mt">${DECISION_ORDER.map(([, label, c]) =>
  `<span><i style="background:${c}"></i>${esc(label)}</span>`).join("")}</div>`;

export function detectionChart(rows) {
  const W = 560, H = 250, L = 46, R = 128, T = 14, B = 40;
  const mults = [...new Set(rows.flatMap((d) => d.rows.map((r) => r.multiple)))].sort((a, b) => a - b);
  const xmax = Math.max(...mults, 1);
  const X = (m) => L + (m / xmax) * (W - L - R), Y = (v) => T + (1 - v) * (H - T - B);
  const mean = mults.map((m) => {
    const v = rows.map((d) => d.rows.find((r) => r.multiple === m)?.scale).filter((x) => x !== undefined);
    return { m, v: v.reduce((a, b) => a + b, 0) / Math.max(v.length, 1) };
  });
  const path = (pts) => pts.map((p, i) => `${i ? "L" : "M"}${X(p.m).toFixed(1)},${Y(p.v).toFixed(1)}`).join("");
  const refs = [[0.025, "alarm palsu 2,5%"], [0.8, "daya rencana 80%"]];
  return `${svgOpen(W, H, "Uji deteksi")}
    ${[0, 0.25, 0.5, 0.75, 1].map((t) => `<line x1="${L}" x2="${W - R}" y1="${Y(t)}" y2="${Y(t)}" stroke="var(--line)"/>
      <text x="${L - 8}" y="${Y(t) + 4}" text-anchor="end" font-size="11" fill="var(--ink-3)">${Math.round(t * 100)}%</text>`).join("")}
    ${refs.map(([v, label]) => `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--ink-3)" stroke-dasharray="4 4"/>
      <text x="${W - R + 6}" y="${Y(v) + 4}" font-size="11" fill="var(--ink-3)">${esc(label)}</text>`).join("")}
    ${mults.map((m) => `<text x="${X(m)}" y="${H - B + 18}" text-anchor="middle" font-size="11" fill="var(--ink-3)">${m === 0 ? "nol" : `${String(m).replace(".", ",")}× MDE`}</text>`).join("")}
    <text x="${(L + W - R) / 2}" y="${H - 3}" text-anchor="middle" font-size="11" fill="var(--ink-3)">efek yang ditambahkan ke data nyata</text>
    ${rows.length > 1 ? rows.map((d) => `<path d="${path(d.rows.map((r) => ({ m: r.multiple, v: r.scale })))}" fill="none" stroke="var(--ink-4)" stroke-width="1.2" opacity=".7"/>`).join("") : ""}
    <path d="${path(mean)}" fill="none" stroke="var(--brand)" stroke-width="2.4"/>
    ${mean.map((p) => `<g><title>${p.m === 0 ? "Efek nol" : `Efek ${p.m}× MDE`}: mesin memutuskan scale pada ${pct(p.v, 1)} pengulangan</title>
      <circle cx="${X(p.m)}" cy="${Y(p.v)}" r="12" fill="transparent"/>
      <circle cx="${X(p.m)}" cy="${Y(p.v)}" r="4.5" fill="var(--brand)" stroke="var(--surface)" stroke-width="2"/></g>`).join("")}
  </svg>
  <div class="legend mt"><span><i style="background:var(--brand)"></i>Rata-rata titik mulai</span>${rows.length > 1 ? `<span><i style="background:var(--ink-4)"></i>Per titik mulai</span>` : ""}</div>`;
}

export function cumulativeChart(rows) {
  const W = 960, H = 280, L = 70, R = 110, T = 14, B = 34;
  const series = [["contribution_delta_rp", "Kontribusi bersih tambahan", "var(--brand)"], ["discount_rp", "Diskon keluar", "var(--brand-2)"]];
  const vals = rows.flatMap((r) => series.map(([k]) => r[k] || 0));
  const lo = Math.min(0, ...vals), hi = Math.max(1, ...vals), span = hi - lo || 1;
  const n = rows.length, X = (i) => L + (n > 1 ? i / (n - 1) : 0.5) * (W - L - R), Y = (v) => T + (1 - (v - lo) / span) * (H - T - B);
  const ticks = [lo, (lo + hi) / 2, hi].filter((v, i, a) => a.findIndex((x) => Math.abs(x - v) < span * 0.1) === i);
  if (!ticks.some((t) => Math.abs(t) < span * 0.1)) ticks.push(0);
  const xt = n > 1 ? [0, Math.floor((n - 1) / 2), n - 1] : [0];
  return `${svgOpen(W, H, "Kontribusi dan diskon kumulatif")}
    ${ticks.map((t) => `<line x1="${L}" x2="${W - R}" y1="${Y(t)}" y2="${Y(t)}" stroke="${Math.abs(t) < 1e-9 ? "var(--ink-3)" : "var(--line)"}"/>
      <text x="${L - 8}" y="${Y(t) + 4}" text-anchor="end" font-size="11" fill="var(--ink-3)">${esc(rpShort(t))}</text>`).join("")}
    ${xt.map((i) => `<text x="${X(i)}" y="${H - B + 18}" text-anchor="middle" font-size="11" fill="var(--ink-3)">${esc(fmtDate(rows[i].as_of))}</text>`).join("")}
    ${series.map(([k, label, c]) => {
      const d = rows.map((r, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(r[k] || 0).toFixed(1)}`).join("");
      const last = rows[n - 1][k] || 0;
      return `<path d="${d}" fill="none" stroke="${c}" stroke-width="2"/>
        <circle cx="${X(n - 1)}" cy="${Y(last)}" r="4" fill="${c}" stroke="var(--surface)" stroke-width="2"/>
        <text x="${X(n - 1) + 8}" y="${Y(last) + 4}" font-size="11.5" fill="var(--ink)">${esc(rpShort(last))}</text>`;
    }).join("")}
    ${rows.map((r, i) => `<g><title>${esc(fmtDate(r.as_of))}: kontribusi bersih ${esc(rpShort(r.contribution_delta_rp))}, diskon ${esc(rpShort(r.discount_rp))}, voucher ${r.vouchers}</title>
      <rect x="${X(i) - (W - L - R) / Math.max(n, 1) / 2}" y="${T}" width="${(W - L - R) / Math.max(n, 1)}" height="${H - T - B}" fill="transparent"/></g>`).join("")}
  </svg>
  <div class="legend mt">${series.map(([, label, c]) => `<span><i style="background:${c}"></i>${esc(label)}</span>`).join("")}</div>`;
}
