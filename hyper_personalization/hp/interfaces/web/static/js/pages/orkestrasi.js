import { esc } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { BASE, ENGINES, GATES, MODES, PERSONAS, decide } from "./orkestrasi_logic.js";
import { arenaHtml, mountArena } from "./arena.js";

const st = { persona: "rina", s: { ...BASE, ...PERSONAS[0].s }, policy: { mode: "antrean", nboReady: true, full: [], draw: 0.37 }, gate: null };
const SWEEP = 280;
let timers = [];
let arena = null;

const SVG = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const MARK = { ok: SVG('<path d="M5 12l5 5L19 7"/>'), no: SVG('<path d="M6 6l12 12M18 6L6 18"/>'), dim: "", win: SVG('<path d="M12 3l2.6 5.6 6.1.6-4.6 4.1 1.3 6-5.4-3.1-5.4 3.1 1.3-6L3.3 9.2l6.1-.6z"/>') };
const DICE = SVG('<rect x="4" y="4" width="16" height="16" rx="4"/><circle cx="9" cy="9" r="1.2"/><circle cx="15" cy="15" r="1.2"/><circle cx="15" cy="9" r="1.2"/><circle cx="9" cy="15" r="1.2"/>');
const fmt = (v) => v.toLocaleString("id-ID", { maximumFractionDigits: 2 });

function sw(key, label, hint) {
  return `<label class="ox-sw"><span><b>${esc(label)}</b>${hint ? `<small>${esc(hint)}</small>` : ""}</span>
    <input type="checkbox" role="switch" data-s="${key}" ${st.s[key] ? "checked" : ""}><i aria-hidden="true"></i></label>`;
}

function range(key, label, min, max, unit) {
  return `<label class="ox-rg"><span><b>${esc(label)}</b><em data-out="${key}">${st.s[key]} ${unit}</em></span>
    <input type="range" min="${min}" max="${max}" value="${st.s[key]}" data-r="${key}" aria-label="${esc(label)}"></label>`;
}

function controls() {
  const msgs = [0, 1, 2].map((n) => `<button type="button" class="${st.s.msgs === n ? "on" : ""}" data-msgs="${n}">${n}</button>`).join("");
  const modes = MODES.map(([k, l]) => `<button type="button" class="${st.policy.mode === k ? "on" : ""}" data-mode="${k}">${esc(l)}</button>`).join("");
  const full = ENGINES.map((e) => `<button type="button" class="${st.policy.full.includes(e.k) ? "on" : ""}" data-full="${e.k}" aria-pressed="${st.policy.full.includes(e.k)}">${e.k}</button>`).join("");
  return `<aside class="ox-ctl">
    <section><h3>Kondisi member</h3>
      ${range("days", "Hari sejak kunjungan terakhir", 0, 200, "hari")}
      ${range("gap", "Jarak kunjungan khas", 2, 30, "hari")}
      <div class="ox-row"><b>Penawaran dalam 28 hari</b><div class="ox-seg sm">${msgs}</div></div>
      ${sw("consent", "Izin marketing")}${sw("app", "App aktif")}${sw("isNew", "Member baru", "kurang dari 90 hari")}
      ${sw("inExp", "Sedang di eksperimen", "eksperimen aktif mesin lain")}${sw("favOut", "Produk favorit habis", "di toko langganan")}
      ${sw("priceSens", "Peka harga")}${sw("gapCat", "Ada celah kategori", "dibeli di tempat lain")}${sw("pair", "Beli pasangan terpisah")}
      ${sw("fund", "Dana supplier tersedia")}</section>
    <section><h3>Kebijakan orkestrasi</h3>
      <div class="ox-seg col">${modes}</div>
      ${st.policy.mode === "nilai" ? `<label class="ox-sw"><span><b>NBO punya bukti cukup</b><small>minimal 2 mesin dengan bukti per segmen</small></span>
        <input type="checkbox" role="switch" data-p="nboReady" ${st.policy.nboReady ? "checked" : ""}><i aria-hidden="true"></i></label>` : ""}
      ${st.policy.mode === "antrean" ? `<div class="ox-row col"><b>Kuota daya uji sudah penuh</b><small>Klik mesin yang kuotanya penuh</small><div class="ox-full">${full}</div></div>` : ""}
      ${st.policy.mode !== "antrean" ? `<div class="ox-draw"><span>${DICE}<b>Undian</b><em>${fmt(st.policy.draw)}</em></span><button type="button" class="ox-btn" id="ox-roll">Undi ulang</button></div>` : ""}
    </section></aside>`;
}

function board(r) {
  const head = GATES.map((g, i) => `<th scope="col"><button type="button" class="ox-gh ${st.gate === i ? "on" : ""}" data-gate="${i}"><span>${i + 1}</span>${esc(g.label)}</button></th>`).join("");
  const rows = r.rows.map((row) => `<tr class="${row.cells.some((c) => c?.st === "win") ? "won" : ""}">
    <th scope="row"><span class="ox-code">${row.e.k}</span><span class="ox-en">${esc(row.e.name)}</span></th>
    ${row.cells.map((c, i) => `<td class="ox-c ${c?.st || "dim"}" data-col="${i}" title="${esc(c?.why || "")}"><span>${MARK[c?.st] || ""}</span></td>`).join("")}</tr>`).join("");
  const g = st.gate === null ? null : GATES[st.gate];
  return `<section class="ox-board"><div class="ox-bh"><div><h3>Perjalanan keputusan</h3><p>Setiap baris adalah usulan satu mesin. Setiap kolom adalah gerbang yang harus dilewati.</p></div>
      <button type="button" class="ox-btn" id="ox-replay">${icon("play")}Putar ulang</button></div>
    <div class="ox-scroll"><table class="ox-mx"><thead><tr><th></th>${head}</tr></thead><tbody>${rows}</tbody></table></div>
    <div class="ox-gate">${g ? `<b>${esc(g.label)}</b><p>${esc(g.desc)}</p>` : `<p>Klik judul gerbang untuk penjelasannya. Arahkan ke sel untuk alasannya.</p>`}</div>
    <div class="ox-legend"><span><i class="ok">${MARK.ok}</i>Lolos</span><span><i class="no">${MARK.no}</i>Gugur di sini</span><span><i class="win">${MARK.win}</i>Keputusan akhir</span><span><i class="dim"></i>Sudah gugur</span></div></section>`;
}

function verdict(r) {
  const who = esc(PERSONAS.find((p) => p.id === st.persona)?.name || "member ini");
  const prof = `<div class="ox-prof"><span>Tahap <b>${esc(r.p.stage)}</b></span><span>Lewat jadwal <b>${fmt(r.p.ratio)}×</b></span><span>Mode <b>${esc(MODES.find(([k]) => k === r.mode)[1])}</b></span></div>`;
  const final = `<section class="ox-final ${r.final.kind}"><div class="ox-fi">${r.final.kind === "give" ? icon("send") : icon("lock")}</div>
      <div class="ox-ft"><small>Keputusan untuk ${who}</small><h3>${esc(r.final.title)}</h3><p>${esc(r.final.why)}</p>${prof}</div>
      <div class="ox-fm"><span class="ox-sub">${esc(r.final.sub)}</span></div>${r.note ? `<div class="ox-note">${esc(r.note)}</div>` : ""}</section>`;
  const side = `<aside class="ox-trace"><h4>Jejak keputusan</h4><ol>${r.trace.map((t, i) => `<li class="${t.ok ? "ok" : "no"}" style="--d:${i}">${t.ok ? MARK.ok : MARK.no}<span>${esc(t.t)}</span></li>`).join("")}</ol></aside>`;
  return { final, side };
}

function mainHtml(r) {
  const v = verdict(r);
  return v.final + board(r) + v.side;
}

function sweep(root) {
  timers.forEach(clearTimeout);
  timers = [];
  const out = root.querySelector("#ox-main");
  const mx = root.querySelector(".ox-mx");
  mx.classList.add("hide");
  out.classList.add("wait");
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce) { mx.classList.remove("hide"); out.classList.remove("wait"); return; }
  GATES.forEach((_, i) => timers.push(setTimeout(() => {
    mx.querySelectorAll(`[data-col="${i}"]`).forEach((c) => c.classList.add("show"));
    mx.querySelectorAll("th .ox-gh").forEach((h, j) => h.classList.toggle("now", j === i));
  }, 120 + i * SWEEP)));
  timers.push(setTimeout(() => { mx.classList.remove("hide"); mx.querySelectorAll(".ox-gh.now").forEach((h) => h.classList.remove("now")); out.classList.remove("wait"); }, 160 + GATES.length * SWEEP));
}

function draw(root, animate = true) {
  const r = decide(st.s, st.policy);
  arena?.update(r, st.s, st.policy);
  root.querySelector("#ox-ctl").innerHTML = controls();
  root.querySelector("#ox-main").innerHTML = mainHtml(r);
  root.querySelectorAll("[data-persona]").forEach((b) => b.classList.toggle("on", b.dataset.persona === st.persona));
  bind(root);
  if (animate) sweep(root);
}

function changed(root, sel) { st.persona = "custom"; draw(root); if (sel) root.querySelector(sel)?.focus(); }

function bind(root) {
  root.querySelectorAll("[data-s]").forEach((c) => c.addEventListener("change", () => { st.s[c.dataset.s] = c.checked; changed(root, `[data-s="${c.dataset.s}"]`); }));
  root.querySelectorAll("[data-p]").forEach((c) => c.addEventListener("change", () => { st.policy[c.dataset.p] = c.checked; draw(root); root.querySelector(`[data-p="${c.dataset.p}"]`)?.focus(); }));
  let t = null;
  root.querySelectorAll("[data-r]").forEach((c) => c.addEventListener("input", () => {
    st.s[c.dataset.r] = Number(c.value);
    root.querySelector(`[data-out="${c.dataset.r}"]`).textContent = `${c.value} hari`;
    clearTimeout(t);
    t = setTimeout(() => { st.persona = "custom"; const r = decide(st.s, st.policy); arena?.update(r, st.s, st.policy); root.querySelector("#ox-main").innerHTML = mainHtml(r); bindMain(root); sweep(root); }, 220);
  }));
  root.querySelectorAll("[data-msgs]").forEach((b) => b.addEventListener("click", () => { st.s.msgs = Number(b.dataset.msgs); changed(root); }));
  root.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => { st.policy.mode = b.dataset.mode; draw(root); }));
  root.querySelectorAll("[data-full]").forEach((b) => b.addEventListener("click", () => {
    const k = b.dataset.full;
    st.policy.full = st.policy.full.includes(k) ? st.policy.full.filter((x) => x !== k) : [...st.policy.full, k];
    draw(root);
  }));
  root.querySelector("#ox-roll")?.addEventListener("click", () => { st.policy.draw = Math.floor(Math.random() * 100) / 100; draw(root); });
  bindMain(root);
}

function bindMain(root) {
  root.querySelector("#ox-replay")?.addEventListener("click", () => sweep(root));
  root.querySelectorAll("[data-gate]").forEach((b) => b.addEventListener("click", () => {
    const i = Number(b.dataset.gate);
    st.gate = st.gate === i ? null : i;
    const r = decide(st.s, st.policy);
    root.querySelector(".ox-board").outerHTML = board(r);
    bindMain(root);
  }));
}

export function labHtml(intro = true) {
  return `<div class="ox">
    ${intro ? `<header class="ox-head"><div><h1>Orkestrasi Keputusan</h1>
      <p>Tujuh mesin aksi bisa mengusulkan member yang sama. Lapisan ini memilih satu tindakan terbaik, atau memutuskan diam. Ubah kondisi member dan lihat jalannya keputusan.</p></div>
      <nav class="ox-mods" aria-label="Modul orkestrasi"><a href="#/engine/contact">CPL<span>Contact policy</span></a><a href="#/engine/nba">NBA<span>Next best action</span></a>
        <a href="#/engine/bandit">BDT<span>Bandit</span></a><a href="#/engine/offer_opt">OPT<span>Optimasi offer</span></a></nav></header>` : ""}
    ${arenaHtml()}
    <div class="ox-personas" role="group" aria-label="Contoh member">${PERSONAS.map((p) => `<button type="button" data-persona="${p.id}"><b>${esc(p.name)}</b><small>${esc(p.tag)}</small></button>`).join("")}
      <span class="ox-ill">Member contoh · nilai ilustrasi</span></div>
    <div class="ox-grid"><div id="ox-ctl"></div><div id="ox-main" class="ox-main"></div></div></div>`;
}

export function bindLab(root) {
  arena = mountArena(root);
  root.querySelectorAll("[data-persona]").forEach((b) => b.addEventListener("click", () => {
    const p = PERSONAS.find((x) => x.id === b.dataset.persona);
    st.persona = p.id;
    st.s = { ...BASE, ...p.s };
    if (p.policy) Object.assign(st.policy, p.policy);
    if (arena && arena.mode === "pop") arena.view("one");
    draw(root);
  }));
  draw(root);
}

export async function render(root, ctx) {
  ctx.setCrumbs(["Member Hub", "Orkestrasi Keputusan"]);
  ctx.setEnv(`<span class="pill info">Lab interaktif</span>`);
  root.innerHTML = labHtml(true);
  bindLab(root);
}
