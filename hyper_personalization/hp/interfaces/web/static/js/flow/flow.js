import { esc } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { ring, stage } from "./stage.js";

const SVG = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const PLAY = SVG('<path d="M8 5v14l11-7z"/>');
const PAUSE = SVG('<path d="M8 5v14M16 5v14"/>');
const PREV = SVG('<path d="M15 6l-6 6 6 6"/>');
const NEXT = SVG('<path d="M9 6l6 6-6 6"/>');
const FUNNEL = SVG('<path d="M4 5h16l-6 7v6l-4 2v-8z"/>');
const DICE = SVG('<rect x="4" y="4" width="16" height="16" rx="4"/><circle cx="9" cy="9" r="1.2"/><circle cx="15" cy="15" r="1.2"/><circle cx="15" cy="9" r="1.2"/><circle cx="9" cy="15" r="1.2"/>');

export const KINDS = {
  data: { label: "Data", ic: () => icon("db") },
  model: { label: "Model", ic: () => icon("spark") },
  rule: { label: "Aturan", ic: () => icon("sliders") },
  gate: { label: "Saringan", ic: () => FUNNEL },
  random: { label: "Undian", ic: () => DICE },
  output: { label: "Keluaran", ic: () => icon("send") },
};

const STEP_MS = 4200;
const live = new WeakMap();

function tile(x, side) {
  return `<div class="fl-tile ${side}" data-ic="${esc(x.icon || "")}"><span class="fl-ci">${icon(x.icon || (side === "in" ? "db" : "send"))}</span><span><b>${esc(x.name)}</b>${x.note ? `<small>${esc(x.note)}</small>` : ""}</span></div>`;
}

const countOf = (s, counts) => (s.count ? counts[s.count] ?? (s.count.startsWith("=") ? s.count.slice(1) : null) : null);

function node(s, i, counts) {
  const k = KINDS[s.kind] || KINDS.rule;
  const n = countOf(s, counts);
  return `${i ? `<div class="fl-link" data-l="${i}"><i></i><i></i><i></i></div>` : ""}
    <button type="button" class="fl-node k-${s.kind}" data-i="${i}" aria-label="Langkah ${i + 1}: ${esc(s.title)}">
      <span class="fl-no">${i + 1}</span><span class="fl-ki">${k.ic()}</span>
      <span class="fl-kl">${esc(k.label)}</span><b>${esc(s.title)}</b>${n ? `<span class="fl-count">${esc(n)}</span>` : ""}
    </button>`;
}

function detail(spec, i, counts) {
  const s = spec.steps[i];
  const k = KINDS[s.kind] || KINDS.rule;
  const n = countOf(s, counts);
  return `<div class="fl-dt"><div class="fl-dh"><span class="fl-badge k-${s.kind}">${k.ic()}${esc(k.label)}</span><span class="fl-step">Langkah ${i + 1} dari ${spec.steps.length}</span></div>
      <h4>${esc(s.title)}</h4><p>${esc(s.what)}</p>
      ${s.rules?.length ? `<ul class="fl-rules">${s.rules.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>` : ""}</div>
    <div class="fl-story">${n ? `<div class="fl-n"><span>Di siklus terakhir</span><b>${esc(n)}</b></div>` : ""}
      ${s.example ? `<div class="fl-ex"><span>${icon("users")}Contoh · ilustrasi</span><p>${esc(s.example)}</p></div>` : ""}
      ${s.stop ? `<div class="fl-stop"><span>${icon("alert")}Jika tidak lolos</span><p>${esc(s.stop)}</p></div>` : ""}</div>`;
}

export function flowCard(spec, counts = {}) {
  return `<section class="fl" data-flow="${esc(spec.id)}">
    <div class="fl-head"><div><h3>${esc(spec.heading || "Alur kerja mesin")}</h3><p>${esc(spec.lede || "Dari data yang masuk, setiap langkah yang dilalui, sampai keputusan yang keluar.")}</p></div>
      <div class="fl-ctl"><button type="button" class="fl-b" data-act="prev" aria-label="Langkah sebelumnya">${PREV}</button>
        <button type="button" class="fl-b play" data-act="play" aria-label="Putar atau jeda">${PAUSE}</button>
        <button type="button" class="fl-b" data-act="next" aria-label="Langkah berikutnya">${NEXT}</button></div></div>
    <div class="fl-stage"><canvas class="fl-cv" aria-hidden="true"></canvas>
      <div class="fl-col in"><span class="fl-lab">Data masuk</span>${spec.inputs.map((x) => tile(x, "in")).join("")}</div>
      <div class="fl-core">${ring(spec.steps.length)}<div class="fl-ct"><span class="fl-code">${esc(spec.code || "")}</span>
        <b class="fl-cs">${esc(spec.steps[0].title)}</b><small class="fl-cn">Langkah 1 dari ${spec.steps.length}</small></div></div>
      <div class="fl-col out"><span class="fl-lab">Keputusan keluar</span>${spec.outputs.map((x) => tile(x, "out")).join("")}</div>
      <div class="fl-key" aria-hidden="true"><span><i class="in"></i>Data member</span><span><i class="drop"></i>Gugur di saringan</span><span><i class="out"></i>Keputusan</span><span><i class="ctrl"></i>Pembanding</span></div></div>
    <div class="fl-rail">${spec.steps.map((s, i) => node(s, i, counts)).join("")}</div>
    <div class="fl-prog"><i></i></div>
    <div class="fl-detail" aria-live="polite">${detail(spec, 0, counts)}</div>
  </section>`;
}

export function bindFlow(root, spec, counts = {}) {
  const el = root.querySelector(`.fl[data-flow="${CSS.escape(spec.id)}"]`);
  if (!el) return;
  const prev = live.get(el);
  if (prev) { clearInterval(prev.timer); prev.fx?.stop(); }
  const st = { at: 0, playing: !window.matchMedia("(prefers-reduced-motion: reduce)").matches, timer: null };
  const nodes = [...el.querySelectorAll(".fl-node")];
  const links = [...el.querySelectorAll(".fl-link")];
  const rail = el.querySelector(".fl-rail");
  const segs = [...el.querySelectorAll("[data-seg]")];
  st.fx = stage(el.querySelector(".fl-stage"));
  const show = (i) => {
    st.at = (i + nodes.length) % nodes.length;
    nodes.forEach((n, j) => { n.classList.toggle("on", j === st.at); n.classList.toggle("done", j < st.at); });
    links.forEach((l) => l.classList.toggle("on", Number(l.dataset.l) === st.at));
    links.forEach((l) => l.classList.toggle("done", Number(l.dataset.l) < st.at));
    segs.forEach((g, j) => { g.classList.toggle("on", j === st.at); g.classList.toggle("done", j < st.at); });
    const cur = spec.steps[st.at];
    const cnt = countOf(cur, counts);
    el.querySelector(".fl-cs").textContent = cur.title;
    el.querySelector(".fl-cn").textContent = `Langkah ${st.at + 1} dari ${nodes.length}${cnt ? ` · ${cnt}` : ""}`;
    el.querySelector(".fl-core").dataset.kind = cur.kind;
    st.fx.step(cur.kind);
    el.querySelector(".fl-prog i").style.width = `${((st.at + 1) / nodes.length) * 100}%`;
    el.querySelector(".fl-detail").innerHTML = detail(spec, st.at, counts);
    const n = nodes[st.at];
    const left = n.offsetLeft - rail.clientWidth / 2 + n.clientWidth / 2;
    rail.scrollTo({ left: Math.max(0, left), behavior: "smooth" });
  };
  const tick = () => {
    if (!document.body.contains(el)) { clearInterval(st.timer); st.fx.stop(); return; }
    show(st.at + 1);
  };
  const play = (on) => {
    st.playing = on;
    clearInterval(st.timer);
    if (on) st.timer = setInterval(tick, STEP_MS);
    const b = el.querySelector('[data-act="play"]');
    b.innerHTML = on ? PAUSE : PLAY;
    b.classList.toggle("on", on);
    el.classList.toggle("paused", !on);
  };
  nodes.forEach((n) => n.addEventListener("click", () => { play(false); show(Number(n.dataset.i)); }));
  el.querySelector('[data-act="prev"]').onclick = () => { play(false); show(st.at - 1); };
  el.querySelector('[data-act="next"]').onclick = () => { play(false); show(st.at + 1); };
  el.querySelector('[data-act="play"]').onclick = () => play(!st.playing);
  live.set(el, st);
  show(0);
  play(st.playing);
}

export function countsFrom(meta) {
  const a = meta?.runtime?.audience;
  if (!a) return {};
  const f = (v) => (v === null || v === undefined ? null : `${Number(v).toLocaleString("id-ID")} member`);
  return { population: f(a.population), eligible: f(a.eligible), target: f(a.target) };
}
