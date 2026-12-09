import { esc } from "../core/dom.js";
import { ENGINES, WEIGHT } from "./orkestrasi_logic.js";
import { CAP, SEGMENTS, SPAWN, allocMode, bestFor, sideHtml } from "./arena_panel.js";

const RINGS = ["Izin", "Kunci eksperimen", "Batas frekuensi", "Arbitrase"];
const REJECT = [0.09, 0.06, 0.12, 0.16];
const TAU = Math.PI * 2;
const rnd = (a, b) => a + Math.random() * (b - a);
const pick = (pairs) => { let u = Math.random() * pairs.reduce((a, p) => a + p[1], 0); for (const p of pairs) { u -= p[1]; if (u <= 0) return p[0]; } return pairs[0][0]; };
const bez = (a, b, c, t) => { const u = 1 - t; return { x: u * u * a.x + 2 * u * t * b.x + t * t * c.x, y: u * u * a.y + 2 * u * t * b.y + t * t * c.y }; };

export function arenaHtml() {
  return `<section class="ar" id="ar">
    <div class="ar-head"><div><h3>Arena keputusan</h3><p id="ar-sub"></p></div>
      <div class="ar-view" role="tablist" aria-label="Tampilan arena"><button type="button" role="tab" data-view="pop">Populasi</button><button type="button" role="tab" data-view="one">Satu member</button></div></div>
    <div class="ar-stage"><canvas class="ar-cv" aria-hidden="true"></canvas>
      ${ENGINES.map((e) => `<div class="ar-eng" data-e="${e.k}"><b>${e.k}</b><span>${esc(e.name)}</span></div>`).join("")}
      <div class="ar-core"><small id="ar-cm">Alokasi</small><b id="ar-cn">0</b><span id="ar-cl">member diputuskan</span></div>
      <div class="ar-cap" id="ar-cap" aria-live="polite"></div>
      <div class="ar-side" id="ar-side"></div></div>
    <div class="ar-key"><span><i class="in"></i>Usulan mesin</span><span><i class="drop"></i>Gugur di gerbang</span><span><i class="lose"></i>Kalah di alokasi</span>
      <span><i class="out"></i>Diberi</span><span><i class="hold"></i>Tanpa aksi</span><span><i class="ctrl"></i>Pembanding</span><span class="ar-ill">Arus populasi: ilustrasi</span></div>
  </section>`;
}

export function mountArena(root) {
  const el = root.querySelector("#ar");
  const stageEl = el.querySelector(".ar-stage");
  const cv = el.querySelector(".ar-cv");
  const g = cv.getContext("2d");
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const A = { view: "pop", r: null, s: null, policy: null, awake: new Set(), ps: [], flash: [], spots: [], spotT: 0,
    fill: {}, lane: {}, none: 0, ctrl: 0, decided: 0, rej: [0, 0, 0, 0], seen: [0, 0, 0, 0], w: { ...WEIGHT }, tick: 0, reset: 0, dead: false, pulse: 0, geo: null, col: {}, font: "" };

  const measure = () => {
    const box = stageEl.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const W = box.width, narrow = W < 900;
    stageEl.classList.toggle("narrow", narrow);
    const H = stageEl.getBoundingClientRect().height;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    cv.style.width = `${W}px`; cv.style.height = `${H}px`;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const cx = narrow ? W / 2 : W * 0.33, cy = narrow ? 290 : H / 2;
    const base = Math.min(narrow ? 250 : H * 0.47, narrow ? W * 0.42 : W * 0.26);
    const geo = { W, H, cx, cy, re: base * 0.88, rings: [0.72, 0.61, 0.5, 0.39].map((f) => base * f), core: base * 0.27, ang: {}, at: {} };
    ENGINES.forEach((e, i) => {
      const a = ((235 - i * (110 / 6)) * Math.PI) / 180;
      geo.ang[e.k] = a;
      const t = stageEl.querySelector(`.ar-eng[data-e="${e.k}"]`);
      t.style.left = `${cx + geo.re * Math.cos(a)}px`; t.style.top = `${cy + geo.re * Math.sin(a)}px`;
    });
    const cap = stageEl.querySelector(".ar-cap");
    cap.style.left = `${cx}px`; cap.style.top = `${cy + geo.rings[0] + 32}px`;
    const core = stageEl.querySelector(".ar-core");
    core.style.left = `${cx}px`; core.style.top = `${cy}px`; core.style.width = core.style.height = `${geo.core * 2}px`;
    el.querySelectorAll("#ar-side [data-t]").forEach((n) => {
      const r = n.getBoundingClientRect();
      geo.at[n.dataset.t] = { x: r.left - box.left + 8, y: r.top - box.top + r.height / 2, n };
    });
    const cs = getComputedStyle(el);
    A.col = Object.fromEntries(["in", "drop", "lose", "out", "hold", "ctrl", "ring", "lab", "bub"].map((k) => [k, cs.getPropertyValue(`--a-${k}`).trim()]));
    A.font = cs.fontFamily;
    A.geo = geo;
  };

  const target = (k) => A.geo.at[k];
  const hit = (k) => {
    const t = target(k);
    if (!t) return;
    t.n.classList.add("hit");
    setTimeout(() => t.n.classList.remove("hit"), 280);
  };
  const setText = (k, v) => { const em = target(k)?.n.querySelector("em, i:last-child"); if (em) em.textContent = v; };

  const emitOut = (key, tone, opts = {}) => {
    const G = A.geo, t = target(key);
    if (!t) return;
    const a = { x: G.cx + G.core * 0.9, y: G.cy + rnd(-G.core * 0.4, G.core * 0.4) };
    A.ps.push({ ph: "out", t: 0, sp: rnd(0.012, 0.018) * (opts.slow ? 0.6 : 1), a, b: { x: a.x + (t.x - a.x) * 0.5, y: t.y + rnd(-30, 30) }, c: { x: t.x, y: t.y },
      key, tone, r: opts.big ? 6 : rnd(1.8, 3), spark: opts.spark, label: opts.label, alpha: opts.dim ? 0.3 : 1, count: opts.count !== false });
  };

  const arrive = (p) => {
    hit(p.key);
    if (!p.count) return;
    if (p.key === "none") setText("none", ++A.none);
    else if (p.key === "ctrl") setText("ctrl", ++A.ctrl);
    else if (p.key.startsWith("seg:")) { A.lane[p.key] = (A.lane[p.key] || 0) + 1; const n = target(p.key)?.n.querySelector("i"); if (n) n.textContent = A.lane[p.key]; }
    else if (A.mode === "antrean") {
      const n = target(p.key)?.n;
      if (n) { n.querySelector(".lvl").style.height = `${Math.min(84, (84 * A.fill[p.key]) / CAP[p.key])}%`; n.querySelector("em").textContent = A.fill[p.key]; }
    }
  };

  const decidePop = (p) => {
    A.decided += 1;
    A.pulse = Math.min(1, A.pulse + 0.08);
    if (Math.random() < 0.14) return emitOut("ctrl", "ctrl", { dim: A.view === "one" });
    const dim = A.view === "one";
    if (A.mode === "antrean") {
      if (A.policy.full.includes(p.e) || (A.fill[p.e] || 0) >= CAP[p.e]) return emitOut("none", "hold", { dim });
      A.fill[p.e] = (A.fill[p.e] || 0) + 1;
      return emitOut(p.e, "out", { dim });
    }
    if (A.mode === "nilai") {
      const seg = pick(SEGMENTS);
      const [k] = bestFor(seg, A.awake);
      if (Math.random() < 0.2 && k) return emitOut(`seg:${seg}`, "out", { spark: true, dim });
      if (!k) return emitOut("none", "hold", { dim });
      if (k === p.e) return emitOut(`seg:${seg}`, "out", { dim });
      return lose(p);
    }
    const max = Math.max(...[...A.awake].map((k) => A.w[k]));
    if (Math.random() < A.w[p.e] / max) return emitOut(p.e, "out", { dim });
    return lose(p);
  };

  const lose = (p) => {
    const G = A.geo;
    A.ps.push({ ph: "fall", x: G.cx + rnd(-10, 10), y: G.cy + rnd(-10, 10), vx: rnd(-0.6, 0.6), vy: rnd(0.4, 1.2), r: 2.2, life: 1, tone: "lose" });
  };

  const spawn = () => {
    const pool = ENGINES.map((e) => [e.k, SPAWN[e.k]]).filter(([k]) => A.awake.has(k));
    if (!pool.length) return;
    const e = pick(pool);
    A.ps.push({ ph: "in", e, a: A.geo.ang[e] + rnd(-0.07, 0.07), t: 0, sp: rnd(0.0045, 0.0075), gate: 0, r: rnd(1.4, 2.6), alpha: A.view === "one" ? 0.22 : 1 });
  };

  const buildSpots = () => {
    A.spots = []; A.spotT = 0; clearCaps();
    if (!A.r || !A.geo) return;
    const props = A.r.rows.filter((row) => row.cells[0]?.st === "ok");
    props.forEach((row, j) => {
      const c = row.cells.findIndex((x, i) => i > 0 && x?.st === "no");
      const win = row.cells.some((x) => x?.st === "win");
      A.spots.push({ ph: "spot", e: row.e.k, a: A.geo.ang[row.e.k], t: 0, r: 4, delay: j * 16, stop: c > 0 && c <= 4 ? c - 1 : null, core: c >= 5 && !win, win,
        why: c > 0 ? row.cells[c].why : "", offer: row.e.offer, done: false });
    });
  };

  const winTarget = (k) => {
    if (A.mode === "nilai") return target(`seg:${A.r.p.stage}`) ? `seg:${A.r.p.stage}` : "none";
    return k;
  };

  const caps = new Map();
  const capEl = el.querySelector("#ar-cap");
  const renderCaps = () => {
    capEl.innerHTML = [...caps.values()].map((c) => `<div class="ar-c ${c.tone}"><i></i><span><b>${esc(c.who.join(", "))}</b> ${esc(c.text)}</span></div>`).join("");
  };
  const say = (key, who, text, tone) => {
    const c = caps.get(key) || { who: [], text, tone };
    if (who && !c.who.includes(who)) c.who.push(who);
    caps.set(key, c);
    renderCaps();
  };
  const clearCaps = () => { caps.clear(); renderCaps(); };

  const drawRings = () => {
    const G = A.geo;
    const stopRing = A.view === "one" ? A.spots.find((s) => s.stop !== null && s.hitAt)?.stop : null;
    g.font = `600 11.5px ${A.font}`;
    g.textAlign = "center";
    G.rings.forEach((r, k) => {
      g.globalAlpha = 1;
      g.strokeStyle = k === stopRing ? A.col.drop : A.col.ring;
      g.lineWidth = k === stopRing ? 2.5 : 1.5;
      g.setLineDash(k === 3 ? [3, 5] : []);
      g.beginPath(); g.arc(G.cx, G.cy, r, 0, TAU); g.stroke();
      g.setLineDash([]);
      const pct = A.seen[k] ? Math.round((100 * A.rej[k]) / A.seen[k]) : 0;
      const label = `${k + 1} ${RINGS[k]}${A.view === "pop" && A.seen[k] > 20 ? `  −${pct}%` : ""}`;
      const w = g.measureText(label).width + 14;
      g.fillStyle = A.col.bub; g.globalAlpha = 0.92;
      g.beginPath(); g.roundRect(G.cx - w / 2, G.cy - r - 9, w, 18, 9); g.fill();
      g.globalAlpha = 1; g.fillStyle = k === stopRing ? A.col.drop : A.col.lab;
      g.fillText(label, G.cx, G.cy - r + 4);
    });
    for (const f of A.flash) {
      g.globalAlpha = f.life; g.strokeStyle = A.col.drop; g.lineWidth = 4; g.lineCap = "round";
      g.beginPath(); g.arc(G.cx, G.cy, G.rings[f.k], f.a - 0.18, f.a + 0.18); g.stroke();
      f.life -= 0.04;
    }
    A.flash = A.flash.filter((f) => f.life > 0);
  };

  const dot = (x, y, r, color, alpha) => { g.globalAlpha = alpha; g.fillStyle = color; g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill(); };

  const step = (p) => {
    const G = A.geo;
    const dist = G.re - (G.re - G.core) * Math.min(p.t, 1);
    const ang = p.a + Math.sin(p.t * 3) * 0.03;
    return { x: G.cx + dist * Math.cos(ang), y: G.cy + dist * Math.sin(ang), dist, ang };
  };

  const bounce = (p, q, tone) => {
    A.ps.push({ ph: "fall", x: q.x, y: q.y, vx: Math.cos(q.ang) * 1.4, vy: Math.sin(q.ang) * 1.4 + 0.4, r: p.r + (p.ph === "spot" ? 3 : 0.6), life: 1, tone });
  };

  const frame = () => {
    if (A.dead) return;
    if (!document.body.contains(el)) { A.dead = true; ro.disconnect(); return; }
    if (!A.geo) { requestAnimationFrame(frame); return; }
    const G = A.geo;
    g.clearRect(0, 0, G.W, G.H);
    A.tick += 1;
    if (A.mode === "adaptif" && A.tick % 80 === 0) {
      const keys = [...A.awake];
      keys.forEach((k) => { A.w[k] = Math.max(0.05, A.w[k] + rnd(-0.02, 0.022) + (k === "AVR" || k === "CMP" ? 0.004 : 0)); });
      const sum = keys.reduce((a, k) => a + A.w[k], 0);
      keys.forEach((k) => {
        A.w[k] /= sum;
        const n = target(k)?.n;
        if (n) { n.querySelector(".ar-dbar i").style.width = `${Math.min(100, A.w[k] * 240)}%`; n.querySelector("em").textContent = `${Math.round(A.w[k] * 100)}%`; }
      });
    }
    if (A.mode === "antrean" && !A.reset) {
      const open = [...A.awake].filter((k) => !A.policy.full.includes(k));
      if (open.length && open.every((k) => (A.fill[k] || 0) >= CAP[k])) A.reset = A.tick + 90;
    }
    if (A.reset && A.tick >= A.reset) {
      A.reset = 0; A.fill = {};
      el.querySelectorAll(".ar-tank:not(.sleep):not(.full)").forEach((n) => { n.querySelector(".lvl").style.height = "0%"; n.querySelector("em").textContent = "0"; });
      if (A.view === "pop") { say("cycle", "", "Siklus baru: kuota uji diisi ulang", "out"); setTimeout(() => { caps.delete("cycle"); renderCaps(); }, 2500); }
    }
    const glow = g.createRadialGradient(G.cx, G.cy, G.core * 0.8, G.cx, G.cy, G.core * 1.7);
    glow.addColorStop(0, A.col.out); glow.addColorStop(1, "rgba(0,0,0,0)");
    g.globalAlpha = 0.08 + A.pulse * 0.18; g.fillStyle = glow; g.beginPath(); g.arc(G.cx, G.cy, G.core * 1.7, 0, TAU); g.fill();
    A.pulse *= 0.95;
    drawRings();
    if (!reduce) { const rate = A.view === "pop" ? 0.55 : 0.12; if (Math.random() < rate) spawn(); if (A.view === "pop" && Math.random() < rate) spawn(); }
    const keep = [];
    for (const p of A.ps) {
      if (p.ph === "fall") {
        p.x += p.vx; p.y += p.vy; p.vy += 0.06; p.life -= 0.016;
        if (p.life > 0) { dot(p.x, p.y, p.r, A.col[p.tone], p.life * 0.85); keep.push(p); }
        continue;
      }
      if (p.ph === "out") {
        p.t += reduce ? 0 : p.sp;
        const q = bez(p.a, p.b, p.c, Math.min(1, p.t));
        dot(q.x, q.y, p.r, A.col[p.tone], p.alpha);
        if (p.spark) { g.globalAlpha = p.alpha * 0.6; g.strokeStyle = A.col.ctrl; g.lineWidth = 1.2; g.beginPath(); g.arc(q.x, q.y, p.r + 3, 0, TAU); g.stroke(); }
        if (p.t < 1) keep.push(p); else arrive(p);
        continue;
      }
      p.t += reduce ? 0 : p.sp;
      const q = step(p);
      while (p.gate < 4 && q.dist <= G.rings[p.gate]) {
        const k = p.gate;
        const applies = k < 3 || p.e === "PRM" || p.e === "WBK";
        A.seen[k] += 1;
        if (applies && Math.random() < REJECT[k]) { A.rej[k] += 1; A.flash.push({ k, a: q.ang, life: 1 }); bounce(p, q, "drop"); p.dead = true; break; }
        p.gate += 1;
      }
      if (p.dead) continue;
      dot(q.x, q.y, p.r, A.col.in, p.alpha * (0.35 + p.t * 0.6));
      if (p.t < 1) keep.push(p); else decidePop(p);
    }
    A.ps = keep.length > 600 ? keep.slice(-600) : keep;
    if (A.view === "one") spots();
    el.querySelector("#ar-cn").textContent = A.view === "pop" ? A.decided.toLocaleString("id-ID") : el.querySelector("#ar-cn").textContent;
    g.globalAlpha = 1;
    requestAnimationFrame(frame);
  };

  const spots = () => {
    const G = A.geo;
    A.spotT += 1;
    let pending = 0;
    for (const s of A.spots) {
      if (s.done) continue;
      pending += 1;
      if (A.spotT < s.delay) continue;
      s.t = Math.min(1, s.t + 1 / 150);
      const q = step(s);
      if (s.stop !== null && q.dist <= G.rings[s.stop]) {
        s.done = true; s.hitAt = A.spotT;
        A.flash.push({ k: s.stop, a: q.ang, life: 1.4 });
        bounce(s, q, "drop");
        say(`stop:${s.stop}:${s.why}`, s.e, `gugur di ${RINGS[s.stop]}: ${s.why}`, "drop");
        continue;
      }
      g.globalAlpha = 1; g.fillStyle = A.col.in; g.beginPath(); g.arc(q.x, q.y, 7, 0, TAU); g.fill();
      g.fillStyle = A.col.bub; g.font = `700 9px ${A.font}`; g.textAlign = "center"; g.fillText(s.e, q.x, q.y + 3);
      if (s.t >= 1) {
        s.done = true;
        if (s.win) { emitOut(winTarget(s.e), A.r.final.kind === "give" ? "out" : "hold", { big: true, slow: true, count: false }); say("win", s.e, `lolos semua gerbang → ${s.offer}`, "out"); }
        else { lose({}); say(`core:${s.why}`, s.e, `kalah di alokasi: ${s.why}`, "lose"); }
      }
    }
    if (!pending && !A.holdSent && A.r && A.r.final.kind === "hold" && !A.r.rows.some((row) => row.cells.some((c) => c?.st === "win"))) {
      A.holdSent = true;
      emitOut("none", "hold", { big: true, slow: true, count: false });
      say("none", "", A.r.rows.some((row) => row.cells[0]?.st === "ok") ? "Hasil: tidak diberi apa-apa" : "Tidak ada mesin yang mengusulkan member ini", "hold");
    }
    if (A.spotT > 420) { A.holdSent = false; buildSpots(); }
  };

  const ro = new ResizeObserver(() => measure());

  const paintTiles = () => {
    el.querySelectorAll(".ar-eng").forEach((t) => {
      const k = t.dataset.e;
      const row = A.r?.rows.find((r) => r.e.k === k);
      const one = A.view === "one";
      t.classList.toggle("sleep", !A.awake.has(k));
      t.classList.toggle("off", one && row?.cells[0]?.st !== "ok");
      t.classList.toggle("win", one && !!row?.cells.some((c) => c?.st === "win"));
    });
    el.querySelectorAll("[data-view]").forEach((b) => { b.classList.toggle("on", b.dataset.view === A.view); b.setAttribute("aria-selected", b.dataset.view === A.view); });
    const sub = el.querySelector("#ar-sub");
    if (A.view === "pop") { sub.textContent = "Ribuan usulan dari tujuh mesin mengalir bersamaan. Angka di cincin adalah porsi yang gugur di gerbang itu."; el.querySelector("#ar-cl").textContent = "member diputuskan"; }
    else if (A.r) {
      sub.textContent = `${A.r.final.title} — ${A.r.final.sub}`;
      el.querySelector("#ar-cn").textContent = A.r.rows.filter((row) => row.cells[0]?.st === "ok").length;
      el.querySelector("#ar-cl").textContent = "mesin mengusulkan";
    }
    el.querySelector("#ar-cm").textContent = { antrean: "Antrean", nilai: "NBO", adaptif: "Adaptif" }[A.mode];
  };

  const api = {
    update(r, s, policy) {
      const changed = !A.policy || allocMode(policy) !== A.mode || policy.full.join() !== A.policy.full.join() || s.fund !== A.s?.fund || policy.nboReady !== A.policy.nboReady;
      A.r = r; A.s = s; A.policy = { ...policy, full: [...policy.full] };
      A.awake = new Set(ENGINES.map((e) => e.k).filter((k) => k !== "SUP" || s.fund));
      A.mode = allocMode(policy);
      if (changed) {
        el.querySelector("#ar-side").innerHTML = sideHtml(policy, A.awake);
        A.fill = {}; A.lane = {}; A.none = 0; A.ctrl = 0; A.reset = 0;
        A.ps = A.ps.filter((p) => p.ph !== "out");
        measure();
      }
      A.holdSent = false;
      buildSpots();
      paintTiles();
    },
    view(v) { A.view = v; A.holdSent = false; buildSpots(); paintTiles(); },
    get mode() { return A.view; },
  };
  el.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => api.view(b.dataset.view)));
  ro.observe(stageEl);
  requestAnimationFrame(frame);
  return api;
}
