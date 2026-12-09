import { esc, num } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { PROGRAMS, STAGES } from "./hub_data.js";

export const KIND = {
  DIBERI: { key: "give", label: "Diberi", long: "Diberi treatment" },
  "TIDAK DIBERI": { key: "hold", label: "Tidak diberi", long: "Sengaja tidak diberi" },
  PEMBANDING: { key: "ctrl", label: "Pembanding", long: "Kelompok pembanding" },
};

export function rpShort(v) {
  const a = Math.abs(v);
  if (a >= 1e9) return `Rp${num(v / 1e9, 1)} M`;
  if (a >= 1e6) return `Rp${num(v / 1e6, 1)} jt`;
  if (a >= 1e3) return `Rp${num(v / 1e3)} rb`;
  return `Rp${num(v)}`;
}

export const signed = (v) => (v > 0 ? `+${rpShort(v)}` : v < 0 ? `−${rpShort(-v)}` : rpShort(0));
export const freq = (v) => (v >= 1 ? `${num(v)}× seminggu` : v >= 0.5 ? "2× sebulan" : "jarang datang");
const glyph = { give: "send", hold: "lock", ctrl: "scale" };

export function track(stage, labels = false) {
  const at = STAGES.indexOf(stage);
  const late = at >= 3;
  return `<span class="pm-track ${labels ? "big" : ""}" aria-label="Tahap ${esc(stage)}">${STAGES.map((s, i) =>
    `<i class="${i === at ? (late ? "on late" : "on") : i < at ? "past" : ""}">${labels ? `<em>${esc(s)}</em>` : ""}</i>`).join("")}</span>`;
}

function totals(rows) {
  const t = { n: rows.length, give: 0, hold: 0, ctrl: 0, used: 0, lift: 0, cost: 0, saved: 0 };
  rows.forEach((m) => {
    t[KIND[m.decision].key] += 1;
    if (m.used) t.used += 1;
    t.lift += m.lift; t.cost += m.cost; t.saved += m.saved;
  });
  return t;
}

export function hero(rows, active) {
  const t = totals(rows);
  const seg = (d) => {
    const n = t[KIND[d].key];
    return n ? `<button type="button" class="pm-seg ${KIND[d].key} ${active && active !== d ? "dim" : ""}" style="flex:${n}" data-dec="${d}"
      title="${esc(KIND[d].long)}: ${num(n)}" aria-label="${esc(KIND[d].long)} ${num(n)} member"></button>` : "";
  };
  const leg = (d) => `<button type="button" class="pm-leg ${active === d ? "on" : ""}" data-dec="${d}"><i class="${KIND[d].key}"></i>${esc(KIND[d].long)}<b>${num(t[KIND[d].key])}</b></button>`;
  const fig = (l, v, n) => `<div class="pm-fig"><span>${l}</span><b>${v}</b><small>${n}</small></div>`;
  return `<section class="pm-hero">
    <div class="pm-hero-top">
      <div class="pm-big"><span>Nilai bersih minggu ini</span><b>${signed(t.lift - t.cost)}</b>
        <small>belanja tambahan ${rpShort(t.lift)}, dikurangi diskon ${rpShort(t.cost)}</small></div>
      <div class="pm-figs">${fig("Voucher dipakai", t.give ? `${num((100 * t.used) / t.give, 1)}%` : "—", `${num(t.used)} dari ${num(t.give)}`)}
        ${fig("Diskon dihemat", rpShort(t.saved), "dari member yang tetap belanja")}</div>
    </div>
    <div class="pm-split-h"><span>Ke mana keputusan minggu ini</span><small>${num(t.n)} member</small></div>
    <div class="pm-split">${seg("DIBERI")}${seg("TIDAK DIBERI")}${seg("PEMBANDING")}</div>
    <div class="pm-legend">${leg("DIBERI")}${leg("TIDAK DIBERI")}${leg("PEMBANDING")}</div>
  </section>`;
}

function outcome(m) {
  if (m.decision === "DIBERI") return m.used
    ? `<b class="up">${signed(m.value)}</b><small>dipakai</small>` : `<b class="flat">—</b><small>belum dipakai</small>`;
  if (m.decision === "TIDAK DIBERI") return `<b class="flat">${m.saved ? rpShort(m.saved) : "—"}</b><small>${m.result === "Tetap belanja" ? "dihemat" : "belum belanja"}</small>`;
  return `<b class="flat">—</b><small>pembanding</small>`;
}

function row(m, sel) {
  const k = KIND[m.decision].key;
  return `<button type="button" class="pm-row ${sel ? "sel" : ""}" data-id="${m.i}" aria-pressed="${sel}">
    <span class="pm-glyph ${k}">${icon(glyph[k])}</span>
    <span class="pm-main">
      <span class="pm-l1"><b>${esc(m.id)}</b><span>${esc(m.storeName.replace("Pepito ", ""))}</span>${track(m.stage)}<span class="pm-st">${esc(m.stage)}</span></span>
      <span class="pm-l2">${esc(m.offer)}${m.prog ? `<em>${esc(PROGRAMS[m.prog].name)}</em>` : ""}</span>
      <span class="pm-l3">${esc(m.why)}</span>
    </span>
    <span class="pm-out">${outcome(m)}</span>
  </button>`;
}

export function list(rows, shown, sel) {
  if (!rows.length) return `<div class="pm-empty">${icon("users")}<b>Tidak ada member yang cocok</b><span>Ubah filter atau kosongkan pencarian.</span></div>`;
  return `<div class="pm-list">${rows.slice(0, shown).map((m) => row(m, m.i === sel)).join("")}</div>
    <div class="pm-more"><span>${num(Math.min(shown, rows.length))} dari ${num(rows.length)} member</span>
    ${shown < rows.length ? `<button class="pm-link" id="pm-more" type="button">Tampilkan lagi</button>` : ""}</div>`;
}

function group(rows, key) {
  const out = new Map();
  rows.forEach((m) => {
    const k = key(m);
    if (k === null) return;
    const g = out.get(k) || { key: k, rows: [], value: 0, progs: {} };
    g.rows.push(m); g.value += m.value;
    if (m.prog) g.progs[m.prog] = (g.progs[m.prog] || 0) + m.value;
    out.set(k, g);
  });
  return [...out.values()];
}

export function stores(rows, names) {
  const gs = group(rows, (m) => m.store).sort((a, b) => b.value - a.value);
  const name = Object.fromEntries(names);
  return `<div class="pm-tiles">${gs.map((g) => {
    const t = totals(g.rows);
    const best = Object.entries(g.progs).sort((a, b) => b[1] - a[1])[0];
    const part = (k) => (t[k] ? `<i class="${k}" style="flex:${t[k]}"></i>` : "");
    return `<button type="button" class="pm-tile" data-store="${esc(g.key)}">
      <span class="pm-tl"><b>${esc(name[g.key] || g.key)}</b><small>Toko ${esc(g.key)} · ${num(t.n)} member</small></span>
      <span class="pm-tv">${signed(g.value)}</span>
      <span class="pm-mini">${part("give")}${part("hold")}${part("ctrl")}</span>
      <span class="pm-tm"><span>${t.give ? num((100 * t.used) / t.give, 1) : 0}% voucher dipakai</span><span>${best ? `Terbaik: ${esc(PROGRAMS[best[0]].name)}` : ""}</span></span>
    </button>`;
  }).join("")}</div>`;
}

export function programs(rows) {
  const by = Object.fromEntries(group(rows, (m) => m.prog).map((g) => [g.key, g]));
  const top = Math.max(1, ...Object.values(by).map((g) => Math.abs(g.value)));
  const hold = rows.filter((m) => m.decision === "TIDAK DIBERI");
  const line = (k, p) => {
    const g = by[k];
    const t = g ? totals(g.rows) : null;
    const state = { Bekerja: "run", "Sedang belajar": "learn", "Menunggu data": "wait" }[p.status];
    return `<button type="button" class="pm-prow" data-prog="${k}">
      <span class="pm-pn"><b>${esc(p.name)}</b><small>${esc(p.does)}</small></span>
      <span class="pm-ps ${state}">${esc(p.status)}</span>
      <span class="pm-pbar">${g ? `<i style="width:${Math.max(2, (100 * Math.abs(g.value)) / top)}%"></i>` : ""}</span>
      <span class="pm-pv">${g ? `<b>${signed(g.value)}</b><small>${num(t.give)} member · ${num((100 * t.used) / Math.max(1, t.give), 1)}% dipakai</small>` : `<b class="flat">—</b><small>belum memberi treatment</small>`}</span>
    </button>`;
  };
  return `<div class="pm-plist">${Object.entries(PROGRAMS).map(([k, p]) => line(k, p)).join("")}
    <button type="button" class="pm-prow" data-prog="NONE"><span class="pm-pn"><b>Tidak diberi apa-apa</b><small>Mesin memilih diam karena voucher tidak akan menambah nilai.</small></span>
      <span class="pm-ps hold">Keputusan</span><span class="pm-pbar"></span>
      <span class="pm-pv"><b>${rpShort(hold.reduce((s, m) => s + m.saved, 0))}</b><small>dihemat dari ${num(hold.length)} member</small></span></button></div>`;
}
