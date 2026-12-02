import { esc, num, title } from "./core/dom.js";
import { icon } from "./core/icons.js";
import { pill, tip } from "./core/ui.js";
import { tileBadge } from "./team.js";

export const STATUS_ORDER = ["shadow", "built", "partial", "planned", "deferred"];

const PHASE_STATE = { partial: ["Sebagian", "gold"], now: ["Berjalan", "info"], next: ["Berikutnya", "warn"], "": ["Belum dimulai", "idle"] };

export function liveCard(e) {
  const rt = e.runtime;
  let body = "";
  if (rt) {
    const h = rt.headline, au = rt.audience, unit = h?.unit || "kategori";
    if (au) body += `<div class="mk"><div><b>${num(au.eligible)}</b><span>member memenuhi syarat</span></div>
      <div><b>${num(au.target)}</b><span>target eksperimen</span></div><div><b>${h ? `${h.passed}/${h.candidates}` : "…"}</b><span>${esc(unit)} layak diuji</span></div></div>`;
    body += `<div class="live-box"><span>${h ? `Rekomendasi: <b>${h.status === "GO" ? esc(h.title || title(h.category)) : "Tidak diluncurkan"}</b> · ${h.passed}/${h.candidates} ${esc(unit)} layak` : esc(rt.message) + "…"}</span>
      ${h ? pill(h.status) : '<span class="spin"></span>'}</div>`;
  }
  return `<div class="ecard live" data-id="${e.id}">
    <div class="hd"><div class="code">${esc(e.code)}</div><div style="flex:1;min-width:0"><h3>${esc(e.name)}</h3>
      <div class="small muted">${esc(e.channel)} · ${esc(e.phase)}</div></div>${pill("shadow")}</div>
    <p class="q">${esc(e.question)}</p>${body}
    <div class="ft"><span>${esc(e.metric)}</span><span class="open">Buka ${icon("arrow")}</span></div></div>`;
}

export function coverage(p) {
  const total = p.engines.length;
  const count = (s, list = p.engines) => list.filter((e) => e.status === s).length;
  const label = Object.fromEntries(p.statuses.map((s) => [s.id, s.label]));
  const seg = (list) => `<div class="segbar">${STATUS_ORDER.map((s) => {
    const n = count(s, list);
    return n ? `<i class="st-${s}" style="flex:${n}" title="${esc(label[s])}: ${n}"></i>` : "";
  }).join("")}</div>`;
  const legend = STATUS_ORDER.map((s) => `<span><i class="st-${s}"></i>${esc(label[s])} <b>${count(s)}</b></span>`).join("");
  const rows = p.layers.map((l) => {
    const list = p.engines.filter((e) => e.layer === l.id);
    return `<div class="cov-row"><span>${esc(l.name)}</span>${seg(list)}<b>${list.length}</b></div>`;
  }).join("");
  return `<div class="card"><div class="card-h"><h3>Cakupan program</h3>${tip("Seluruh modul dari dokumen strategi dan kesepakatan diskusi. Status menunjukkan kondisi kode saat ini, bukan rencana.")}<span class="sub">${total} modul · 6 lapisan</span></div>
    ${seg(p.engines)}<div class="cov-legend">${legend}</div><div class="cov-rows">${rows}</div></div>`;
}

function tile(e, filter) {
  const match = (!filter.phase || e.phase_no === filter.phase) && (!filter.status || e.status === filter.status);
  return `<div class="mtile st-${e.status} ${e.live ? "is-live" : ""} ${match ? "" : "dim"}" data-id="${e.id}" tabindex="0">
    <div class="mt-h"><span class="code">${esc(e.code)}</span><b>${esc(e.name)}</b><button class="mt-doc" data-doc="module/${e.id}" data-doc-title="${esc(e.code)} · ${esc(e.name)}" title="Penjelasan modul">${icon("info")}</button></div>
    <p>${esc(e.question)}</p>
    <div class="mt-f"><span>${esc(e.phase)}</span>${pill(e.status)}</div>${tileBadge(e)}</div>`;
}

export function layerMap(p, filter) {
  return p.layers.map((l, i) => {
    const list = p.engines.filter((e) => e.layer === l.id);
    return `<div class="layer"><div class="layer-h"><span class="no">${i + 1}</span><div><h3>${esc(l.name)}</h3><p>${esc(l.desc)}</p></div>
      <span class="ref">${esc(l.ref)} · ${list.length} modul</span></div>
      <div class="tiles">${list.map((e) => tile(e, filter)).join("")}</div></div>`;
  }).join("");
}

export function filters(p, filter) {
  const label = Object.fromEntries(p.statuses.map((s) => [s.id, s.label]));
  const chip = (kind, val, text) => {
    const on = (filter[kind] || null) === val;
    return `<button class="chip ${on ? "on" : ""}" data-kind="${kind}" data-val="${val ?? ""}">${esc(text)}</button>`;
  };
  return `<div class="filters"><div><span>Tahap</span>${chip("phase", null, "Semua")}${p.phases.map((ph) => chip("phase", ph.no, String(ph.no))).join("")}</div>
    <div><span>Status</span>${chip("status", null, "Semua")}${STATUS_ORDER.map((s) => chip("status", s, label[s])).join("")}</div></div>`;
}

export function roadmap(p, filter) {
  return `<div class="roadmap">${p.phases.map((ph) => {
    const [txt, tn] = PHASE_STATE[ph.state] || PHASE_STATE[""];
    const n = p.engines.filter((e) => e.phase_no === ph.no).length;
    return `<div class="ph ${ph.state} ${filter.phase === ph.no ? "sel" : ""}" data-phase="${ph.no}">
      <div class="ph-h"><b>Tahap ${ph.no}</b><span class="pill plain ${tn}">${txt}</span></div>
      <div class="ph-n">${esc(ph.name)}</div><div class="ph-f">${esc(ph.focus)}</div>
      <div class="ph-x"><span>Selesai jika</span>${esc(ph.exit)}</div><div class="ph-c">${n} modul</div></div>`;
  }).join("")}</div>`;
}
