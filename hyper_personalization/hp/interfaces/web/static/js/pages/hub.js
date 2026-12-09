import { esc, num } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { PROGRAMS, STAGES, STORES, members } from "./hub_data.js";
import { detail } from "./hub_detail.js";
import { KIND, hero, list, programs, stores } from "./hub_views.js";

const st = { stores: new Set(), prog: "", stage: "", result: "", decision: "", q: "", view: "member", shown: 40, sel: null, menu: null, find: "" };
const RESULT = [["used", "Voucher dipakai"], ["unused", "Belum dipakai"], ["none", "Tanpa voucher"]];
const VIEWS = [["member", "Member"], ["toko", "Toko"], ["program", "Program"]];
const SVG = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const SEARCH = SVG('<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>');
const DOWN = SVG('<path d="M7 10l5 5 5-5"/>');
const SAVE = SVG('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>');
const CHECK = SVG('<path d="M5 12l5 5L19 7"/>');
let bound = false;

const wide = () => window.matchMedia("(min-width: 1280px)").matches;
const progName = (v) => (v === "NONE" ? "Tidak diberi apa-apa" : PROGRAMS[v]?.name || v);

function filtered() {
  const q = st.q.replace(/\s/g, "");
  return members().filter((m) => (!st.stores.size || st.stores.has(m.store))
    && (!st.prog || (st.prog === "NONE" ? m.decision === "TIDAK DIBERI" : m.prog === st.prog))
    && (!st.decision || m.decision === st.decision) && (!st.stage || m.stage === st.stage)
    && (!st.result || (st.result === "used" ? m.used : st.result === "unused" ? m.decision === "DIBERI" && !m.used : m.decision !== "DIBERI"))
    && (!q || m.id.replace(/\s/g, "").includes(q)));
}

function storeValue() {
  if (!st.stores.size) return "";
  if (st.stores.size === 1) return STORES.find(([c]) => st.stores.has(c))[1].replace("Pepito ", "");
  return `${st.stores.size} toko`;
}

function menu(key) {
  if (key === "toko") {
    const f = st.find.toLowerCase();
    const shown = STORES.filter(([c, n]) => !f || `${c} ${n}`.toLowerCase().includes(f));
    return `<div class="pm-menu wide"><label class="pm-mfind">${SEARCH}<input id="pm-find" type="search" placeholder="Cari toko" value="${esc(st.find)}" aria-label="Cari toko"></label>
      ${shown.map(([c, n]) => `<label class="pm-mi"><input type="checkbox" data-store="${c}" ${st.stores.has(c) ? "checked" : ""}><span>${esc(n)}</span><small>${c}</small></label>`).join("")}
      <div class="pm-mf"><span class="pm-mc">${st.stores.size ? `${st.stores.size} dipilih` : "Semua toko"}</span><button type="button" class="pm-link" data-stores="all">Tampilkan semua toko</button></div></div>`;
  }
  const opts = key === "prog" ? [...Object.entries(PROGRAMS).map(([k, p]) => [k, p.name]), ["NONE", "Tidak diberi apa-apa"]]
    : key === "stage" ? STAGES.map((s) => [s, s]) : RESULT;
  const item = ([v, l]) => `<button type="button" class="pm-mi ${st[key] === v ? "on" : ""}" data-set="${key}" data-v="${esc(v)}"><span class="pm-ck">${st[key] === v ? CHECK : ""}</span><span>${esc(l)}</span></button>`;
  return `<div class="pm-menu">${item(["", "Semua"])}<div class="pm-sep"></div>${opts.map(item).join("")}</div>`;
}

function facet(key, label, value) {
  return `<div class="pm-fw"><button type="button" class="pm-facet ${value ? "set" : ""}" data-menu="${key}" aria-expanded="${st.menu === key}">
    <span>${esc(label)}</span>${value ? `<b>${esc(value)}</b>` : ""}${DOWN}</button>${st.menu === key ? menu(key) : ""}</div>`;
}

function tokens() {
  const t = [];
  if (st.decision) t.push(["decision", KIND[st.decision].long]);
  if (st.stores.size) t.push(["stores", storeValue()]);
  if (st.prog) t.push(["prog", progName(st.prog)]);
  if (st.stage) t.push(["stage", `Tahap ${st.stage}`]);
  if (st.result) t.push(["result", RESULT.find(([v]) => v === st.result)[1]]);
  if (!t.length) return "";
  return `<div class="pm-tokens">${t.map(([k, l]) => `<button type="button" class="pm-token" data-clear="${k}" aria-label="Hapus filter ${esc(l)}">${esc(l)}${icon("x")}</button>`).join("")}
    <button type="button" class="pm-link" data-clear="all">Hapus semua</button></div>`;
}

function body(rows) {
  if (st.view === "toko") return `${hero(rows, st.decision)}<div class="pm-sec-h"><h2>Per toko</h2><span>Diurutkan dari nilai bersih tertinggi</span></div>${stores(rows, STORES)}`;
  if (st.view === "program") return `${hero(rows, st.decision)}<div class="pm-sec-h"><h2>Per program</h2><span>Panjang bar = besar nilai bersih</span></div>${programs(rows)}`;
  if (wide() && (st.sel === null || !rows.some((m) => m.i === st.sel))) st.sel = rows[0]?.i ?? null;
  const sel = st.sel === null ? null : members()[st.sel];
  return `${hero(rows, st.decision)}<div class="pm-split-view"><div class="pm-col">${list(rows, st.shown, st.sel)}</div>
    <aside class="pm-pane" aria-label="Detail member">${detail(sel && rows.includes(sel) ? sel : null, false)}</aside></div>`;
}

function page(rows) {
  return `<div class="pm">
    <header class="pm-head"><div><h1>Personalisasi Member</h1>
      <p>Minggu 30 Nov – 6 Des 2026 <span>·</span> ${num(members().length)} member di ${STORES.length} toko <span>·</span> diperbarui Senin pagi</p></div>
      <div class="pm-views" role="tablist">${VIEWS.map(([v, l]) => `<button type="button" role="tab" aria-selected="${st.view === v}" class="${st.view === v ? "on" : ""}" data-view="${v}">${l}</button>`).join("")}</div></header>
    <div class="pm-bar">
      <label class="pm-q">${SEARCH}<input id="pm-q" type="search" inputmode="numeric" placeholder="Cari nomor member" value="${esc(st.q)}" aria-label="Cari nomor member"></label>
      <div class="pm-facets">${facet("toko", "Toko", storeValue())}${facet("prog", "Program", st.prog ? progName(st.prog) : "")}
        ${facet("stage", "Tahap", st.stage)}${facet("result", "Hasil", st.result ? RESULT.find(([v]) => v === st.result)[1] : "")}
        <button type="button" class="pm-icon" id="pm-export" aria-label="Unduh CSV" title="Unduh CSV">${SAVE}</button></div>
    </div>
    ${tokens()}<div id="pm-body">${body(rows)}</div></div>`;
}

function csv(rows) {
  const head = ["nomor_member", "toko", "tahap", "keputusan", "program", "penawaran", "alasan", "hasil", "nilai_bersih"];
  const q = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = rows.map((m) => [m.id, m.store, m.stage, KIND[m.decision].long, m.prog ? PROGRAMS[m.prog].name : "", m.offer, m.why, m.result, m.value].map(q).join(","));
  const url = URL.createObjectURL(new Blob([[head.join(","), ...lines].join("\n")], { type: "text/csv" }));
  Object.assign(document.createElement("a"), { href: url, download: "personalisasi_member.csv" }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function sheet(m) {
  document.querySelector(".pm-layer")?.remove();
  const layer = document.createElement("div");
  layer.className = "pm-layer";
  layer.innerHTML = `<div class="pm-scrim" data-close="1"></div><aside class="pm-sheet" role="dialog" aria-label="Detail member">${detail(m, true)}</aside>`;
  document.body.appendChild(layer);
  const close = () => { layer.remove(); document.removeEventListener("keydown", key); };
  const key = (e) => { if (e.key === "Escape") close(); };
  layer.querySelectorAll("[data-close]").forEach((n) => n.addEventListener("click", close));
  document.addEventListener("keydown", key);
  layer.querySelector(".pm-x")?.focus();
}

function reset(k) {
  if (k === "all") { Object.assign(st, { stores: new Set(), prog: "", stage: "", result: "", decision: "", q: "" }); return; }
  if (k === "stores") st.stores = new Set(); else st[k] = "";
}

function bindBody(root) {
  const redraw = () => draw(root);
  root.querySelectorAll("#pm-body [data-dec]").forEach((b) => b.addEventListener("click", () => { st.decision = st.decision === b.dataset.dec ? "" : b.dataset.dec; st.shown = 40; redraw(); }));
  root.querySelector("#pm-more")?.addEventListener("click", () => { st.shown += 40; draw(root, true); });
  root.querySelectorAll(".pm-row").forEach((r) => r.addEventListener("click", () => {
    const m = members()[Number(r.dataset.id)];
    if (!wide()) { sheet(m); return; }
    st.sel = m.i;
    root.querySelectorAll(".pm-row.sel").forEach((x) => { x.classList.remove("sel"); x.setAttribute("aria-pressed", "false"); });
    r.classList.add("sel"); r.setAttribute("aria-pressed", "true");
    const pane = root.querySelector(".pm-pane");
    pane.innerHTML = detail(m, false);
    pane.scrollTop = 0;
  }));
  root.querySelectorAll("#pm-body button[data-store]").forEach((b) => b.addEventListener("click", () => { st.stores = new Set([b.dataset.store]); st.view = "member"; redraw(); }));
  root.querySelectorAll("#pm-body [data-prog]").forEach((b) => b.addEventListener("click", () => { st.prog = b.dataset.prog; st.view = "member"; redraw(); }));
}

function bind(root) {
  const redraw = () => draw(root);
  root.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => { st.view = b.dataset.view; redraw(); }));
  root.querySelectorAll("[data-menu]").forEach((b) => b.addEventListener("click", () => { st.menu = st.menu === b.dataset.menu ? null : b.dataset.menu; st.find = ""; redraw(); root.querySelector("#pm-find")?.focus(); }));
  root.querySelectorAll("[data-set]").forEach((b) => b.addEventListener("click", () => { st[b.dataset.set] = b.dataset.v; st.menu = null; st.shown = 40; redraw(); }));
  root.querySelectorAll(".pm-menu input[data-store]").forEach((c) => c.addEventListener("change", () => {
    if (c.checked) st.stores.add(c.dataset.store); else st.stores.delete(c.dataset.store);
    if (st.stores.size === STORES.length) st.stores.clear();
    st.shown = 40; redraw();
  }));
  root.querySelectorAll("[data-stores]").forEach((b) => b.addEventListener("click", () => { st.stores = new Set(); st.menu = null; redraw(); }));
  root.querySelectorAll("[data-clear]").forEach((b) => b.addEventListener("click", () => { reset(b.dataset.clear); st.shown = 40; redraw(); }));
  const find = root.querySelector("#pm-find");
  if (find) find.oninput = () => { st.find = find.value; redraw(); const f = root.querySelector("#pm-find"); f.focus(); f.setSelectionRange(f.value.length, f.value.length); };
  const q = root.querySelector("#pm-q");
  q.oninput = () => { st.q = q.value; st.shown = 40; draw(root, true); };
  root.querySelector("#pm-export").onclick = () => csv(filtered());
  bindBody(root);
}

function draw(root, onlyBody) {
  const rows = filtered();
  if (onlyBody) { root.querySelector("#pm-body").innerHTML = body(rows); bindBody(root); return; }
  const main = document.querySelector(".main");
  const y = main?.scrollTop || 0;
  root.innerHTML = page(rows);
  bind(root);
  if (main) main.scrollTop = y;
}

export async function render(root, ctx) {
  ctx.setCrumbs(["Member Hub", "Personalisasi Member"]);
  ctx.setEnv(`<span class="pill warn">Data contoh</span>`);
  draw(root);
  if (bound) return;
  bound = true;
  document.addEventListener("click", (e) => {
    const pm = document.querySelector("#content .pm");
    if (!st.menu || !pm || e.target.closest(".pm-fw")) return;
    st.menu = null;
    draw(pm.parentElement);
  });
  let was = wide();
  window.addEventListener("resize", () => {
    const pm = document.querySelector("#content .pm");
    if (!pm || wide() === was) return;
    was = wide();
    if (was) document.querySelector(".pm-layer")?.remove();
    draw(pm.parentElement);
  });
}
