import { fmtDate } from "../core/dom.js";
import { card } from "../core/ui.js";
import { PAUSE, PLAY, events, isProj, marks, pipeShell, pipeValues, programs, progressShell } from "./replay_parts.js";

let play = null;
const SPEEDS = [1, 2, 4];
const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function tween(el, from, to, fmt, ms) {
  if (still() || from === to || ms < 60) { el.textContent = fmt(to); return; }
  const t0 = performance.now();
  const step = (t) => {
    const k = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - k, 3);
    el.textContent = fmt(from + (to - from) * e);
    if (k < 1 && el.isConnected) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function bump(el) {
  el.classList.remove("bump");
  void el.offsetWidth;
  el.classList.add("bump");
}

export async function render(root, ctx) {
  const w = ctx.world;
  const n = w.timeline.length;
  if (!n) { root.innerHTML = `<div class="empty">Belum ada data</div>`; return; }
  clearInterval(play);
  play = null;
  let speed = 1;
  root.innerHTML = `<div class="card rk-player">
      <button class="rk-play" id="pl" type="button" aria-label="Putar">${PLAY}</button>
      <div class="rk-when"><b id="dt"></b><span id="wk"></span></div>
      <div class="rk-track"><div class="rail"></div><div class="fill" id="fl"></div>${marks(w)}
        <input type="range" id="sl" min="0" max="${n - 1}" value="${ctx.presenting ? 0 : n - 1}" aria-label="Tanggal"></div>
      <div class="rk-seg" role="group" aria-label="Kecepatan">${SPEEDS.map((s) => `<button type="button" data-s="${s}" class="${s === 1 ? "on" : ""}">${s}×</button>`).join("")}</div>
    </div>
    <div class="mt">${pipeShell()}</div>
    <div class="rk-grid rk-tl mt">
      ${card("Margin bersih kumulatif", progressShell(w), { cls: "rk-progcard" })}
      <div class="card rk-logcard"><div class="card-h"><h3>Log aktivitas</h3><span class="sub" id="ec"></span></div><div id="pe"></div></div>
    </div>
    <div class="card mt"><div class="card-h"><h3>Per mesin</h3><span class="sub" id="pgs"></span></div><div id="pg"></div></div>`;
  const $ = (s) => root.querySelector(s);
  const sl = $("#sl"), pl = $("#pl"), pipe = root.querySelector(".rk-pipe"), prog = root.querySelector(".rk-prog");
  const geo = JSON.parse(prog.dataset.geo);
  const shown = {};
  const interval = () => (ctx.presenting ? Math.max(400, 50000 / n) : 900) / speed;

  const draw = (animate) => {
    const i = Number(sl.value), day = w.timeline[i];
    const ms = animate ? Math.min(520, interval() * 0.8) : 0;
    $("#dt").textContent = fmtDate(day.date);
    $("#wk").textContent = `Minggu ${i + 1} dari ${n} · ${isProj(w, i) ? "Proyeksi" : "Data nyata"}`;
    $("#fl").style.width = `${n > 1 ? (100 * i) / (n - 1) : 100}%`;
    const vals = pipeValues(w, i);
    for (const [k, v] of Object.entries(vals)) {
      const nd = pipe.querySelector(`[data-k="${k}"]`), el = nd.querySelector(".n");
      const ilus = w.label === "ILUSTRASI";
      nd.classList.toggle("real", v.real && !ilus);
      nd.querySelector(".d").textContent = v.d;
      nd.querySelector(".src em").textContent = ilus ? "Ilustrasi" : v.real ? "Nyata" : "Simulasi";
      if (v.text !== undefined) { el.textContent = v.text; continue; }
      const before = shown[k];
      if (before !== undefined && before !== v.v && animate) bump(nd);
      tween(el, before ?? v.v, v.v, v.f, before === undefined ? 0 : ms);
      shown[k] = v.v;
    }
    const [x, y] = geo[i], W = 640, H = 150;
    prog.querySelector(".clip").setAttribute("width", x);
    prog.querySelector(".cur").setAttribute("x1", x);
    prog.querySelector(".cur").setAttribute("x2", x);
    prog.querySelector(".pt").style.cssText = `left:${(100 * x) / W}%;top:${(100 * y) / H}%`;
    const pv = prog.querySelector(".pv");
    pv.style.cssText = `left:${(100 * x) / W}%;top:${(100 * y) / H}%`;
    pv.classList.toggle("flip", x > W * 0.78);
    pv.textContent = vals.hasil.f(vals.hasil.v);
    $("#pe").innerHTML = events(w, i);
    $("#ec").textContent = `s.d. ${fmtDate(day.date)}`;
    $("#pg").innerHTML = programs(w, i);
    $("#pgs").textContent = `Kumulatif s.d. ${fmtDate(day.date)}`;
  };
  const setBtn = (on) => {
    pl.innerHTML = on ? PAUSE : PLAY;
    pl.setAttribute("aria-label", on ? "Jeda" : "Putar");
    pipe.classList.toggle("playing", on);
    root.querySelector(".rk-player").classList.toggle("playing", on);
  };
  const stop = () => { clearInterval(play); play = null; setBtn(false); };
  const tick = () => {
    if (!document.body.contains(sl)) { clearInterval(play); return; }
    if (Number(sl.value) >= n - 1) { stop(); return; }
    sl.value = Number(sl.value) + 1;
    draw(true);
  };
  const start = () => {
    if (Number(sl.value) >= n - 1) { sl.value = 0; draw(false); }
    setBtn(true);
    play = setInterval(tick, interval());
  };
  sl.oninput = () => { stop(); draw(false); };
  pl.onclick = () => (play ? stop() : start());
  root.querySelectorAll(".rk-seg button").forEach((b) => b.addEventListener("click", () => {
    speed = Number(b.dataset.s);
    root.querySelectorAll(".rk-seg button").forEach((x) => x.classList.toggle("on", x === b));
    if (play) { clearInterval(play); play = setInterval(tick, interval()); }
  }));
  draw(false);
  if (ctx.presenting) start();
}
