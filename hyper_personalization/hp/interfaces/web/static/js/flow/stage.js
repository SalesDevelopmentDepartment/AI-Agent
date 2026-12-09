const TAU = Math.PI * 2;
const rnd = (a, b) => a + Math.random() * (b - a);
const bez = (p0, p1, p2, t) => {
  const u = 1 - t;
  return { x: u * u * p0.x + 2 * u * t * p1.x + t * t * p2.x, y: u * u * p0.y + 2 * u * t * p1.y + t * t * p2.y };
};

export function ring(n, size = 232) {
  const c = size / 2, r = c - 8, gap = n > 1 ? 0.07 : 0;
  const arcs = Array.from({ length: n }, (_, i) => {
    const a0 = -Math.PI / 2 + (i / n) * TAU + gap / 2, a1 = -Math.PI / 2 + ((i + 1) / n) * TAU - gap / 2;
    const p = (a) => `${(c + r * Math.cos(a)).toFixed(2)} ${(c + r * Math.sin(a)).toFixed(2)}`;
    return `<path data-seg="${i}" d="M ${p(a0)} A ${r} ${r} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${p(a1)}"/>`;
  }).join("");
  return `<svg class="fl-ring" viewBox="0 0 ${size} ${size}" aria-hidden="true"><circle class="fl-orbit" cx="${c}" cy="${c}" r="${c - 1}"/>${arcs}</svg>`;
}

export function stage(el) {
  const cv = el.querySelector("canvas");
  const g = cv.getContext("2d");
  const st = { kind: "data", run: true, dead: false, pulse: 0, src: [], dst: [], core: null, w: 0, h: 0, ps: [], flash: [] };
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let col = {};

  const measure = () => {
    const box = el.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    st.w = box.width; st.h = box.height;
    cv.width = Math.round(st.w * dpr); cv.height = Math.round(st.h * dpr);
    cv.style.width = `${st.w}px`; cv.style.height = `${st.h}px`;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const at = (n, side) => { const r = n.getBoundingClientRect(); return { x: (side ? r.left : r.right) - box.left, y: r.top + r.height / 2 - box.top, n }; };
    st.src = [...el.querySelectorAll(".fl-tile.in")].map((n) => at(n, 0));
    st.dst = [...el.querySelectorAll(".fl-tile.out")].map((n) => at(n, 1));
    const c = el.querySelector(".fl-core").getBoundingClientRect();
    st.core = { x: c.left + c.width / 2 - box.left, y: c.top + c.height / 2 - box.top, r: c.width / 2 };
    const cs = getComputedStyle(el);
    col = ["--p-in", "--p-out", "--p-drop", "--p-ctrl", "--p-model", "--p-glow"].reduce((o, k) => ({ ...o, [k]: cs.getPropertyValue(k).trim() }), {});
  };

  const spawnIn = () => {
    if (!st.src.length) return;
    const s = st.src[Math.floor(Math.random() * st.src.length)];
    const end = { x: st.core.x - st.core.r * 0.86, y: st.core.y + rnd(-st.core.r * 0.35, st.core.r * 0.35) };
    st.ps.push({ ph: "in", t: 0, sp: rnd(0.0045, 0.009), a: { x: s.x + 6, y: s.y + rnd(-10, 10) },
      b: { x: s.x + (end.x - s.x) * rnd(0.35, 0.6), y: s.y + rnd(-26, 26) }, c: end, r: rnd(1.3, 3), last: null });
  };

  const spawnOut = () => {
    if (!st.dst.length) return;
    const tone = st.kind === "random" && Math.random() < 0.45 ? "ctrl" : "out";
    const ctrl = st.dst.findIndex((x) => x.n.dataset.ic === "scale");
    const pool = st.dst.map((_, i) => i).filter((i) => (tone === "ctrl" ? i === ctrl : st.kind !== "random" || i !== ctrl));
    const k = tone === "ctrl" && ctrl >= 0 ? ctrl : pool.length ? pool[Math.floor(Math.random() * pool.length)] : Math.floor(Math.random() * st.dst.length);
    const d = st.dst[k];
    const start = { x: st.core.x + st.core.r * 0.86, y: st.core.y + rnd(-st.core.r * 0.3, st.core.r * 0.3) };
    const packet = st.kind === "output" ? Math.random() < 0.35 : Math.random() < 0.06;
    st.ps.push({ ph: "out", t: 0, sp: rnd(0.005, 0.0095), k, a: start, b: { x: start.x + (d.x - start.x) * rnd(0.4, 0.65), y: d.y + rnd(-22, 22) },
      c: { x: d.x - 6, y: d.y + rnd(-8, 8) }, r: packet ? 3.2 : rnd(1.2, 2.6), packet, tone, last: null });
  };

  const drop = (p) => {
    st.ps.push({ ph: "drop", t: 0, x: p.c.x - 4, y: p.c.y, vx: rnd(-1.3, -0.3), vy: rnd(0.1, 1.1), r: p.r + 0.9, life: 1 });
  };

  const dot = (x, y, r, color, alpha) => {
    g.globalAlpha = alpha;
    g.fillStyle = color;
    g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill();
  };

  const frame = () => {
    if (st.dead) return;
    if (!document.body.contains(el)) { st.dead = true; ro.disconnect(); return; }
    g.clearRect(0, 0, st.w, st.h);
    const c = st.core;
    const glow = 0.06 + st.pulse * 0.16;
    const grad = g.createRadialGradient(c.x, c.y, c.r * 0.6, c.x, c.y, c.r * 1.9);
    grad.addColorStop(0, st.kind === "model" ? col["--p-model"] : col["--p-glow"]);
    grad.addColorStop(1, "rgba(0,0,0,0)");
    g.globalAlpha = glow;
    g.fillStyle = grad;
    g.beginPath(); g.arc(c.x, c.y, c.r * 1.9, 0, TAU); g.fill();
    st.pulse *= 0.94;
    if (st.run) {
      const rate = st.kind === "gate" ? 1.1 : st.kind === "output" ? 0.6 : 0.85;
      for (let i = 0; i < 3; i++) if (Math.random() < rate / 2) spawnIn();
    }
    const keep = [];
    for (const p of st.ps) {
      if (p.ph === "drop") {
        p.x += p.vx; p.y += p.vy; p.vy += 0.07; p.life -= 0.014;
        if (p.life > 0) { dot(p.x, p.y, p.r, col["--p-drop"], p.life * 0.9); keep.push(p); }
        continue;
      }
      if (st.run) p.t += p.sp;
      const q = bez(p.a, p.b, p.c, Math.min(p.t, 1));
      const color = p.ph === "in" ? (st.kind === "model" && p.t > 0.6 ? col["--p-model"] : col["--p-in"]) : p.tone === "ctrl" ? col["--p-ctrl"] : col["--p-out"];
      const alpha = p.ph === "in" ? 0.25 + p.t * 0.7 : 0.95 - p.t * 0.35;
      if (p.last) {
        g.globalAlpha = alpha * 0.35; g.strokeStyle = color; g.lineWidth = p.r * (p.packet ? 1.8 : 1); g.lineCap = "round";
        g.beginPath(); g.moveTo(p.last.x, p.last.y); g.lineTo(q.x, q.y); g.stroke();
      }
      if (p.packet) {
        g.globalAlpha = alpha; g.strokeStyle = color; g.lineWidth = p.r * 2; g.lineCap = "round";
        const back = bez(p.a, p.b, p.c, Math.max(0, p.t - 0.06));
        g.beginPath(); g.moveTo(back.x, back.y); g.lineTo(q.x, q.y); g.stroke();
      } else dot(q.x, q.y, p.r, color, alpha);
      p.last = p.packet ? null : q;
      if (p.t < 1) { keep.push(p); continue; }
      if (p.ph === "in") {
        if (st.kind === "gate" && Math.random() < 0.38) drop(p);
        else { st.pulse = Math.min(1, st.pulse + 0.06); if (Math.random() < (st.kind === "gate" ? 0.55 : 0.8)) spawnOut(); }
      } else {
        const t = st.dst[p.k]?.n;
        const now = performance.now();
        if (t && (p.packet || Math.random() < 0.12) && now - (st.flash[p.k] || 0) > 900) {
          st.flash[p.k] = now;
          t.classList.add("hit");
          setTimeout(() => t.classList.remove("hit"), 320);
        }
      }
    }
    st.ps = keep.length > 420 ? keep.slice(-420) : keep;
    g.globalAlpha = 1;
    requestAnimationFrame(frame);
  };

  const ro = new ResizeObserver(() => measure());
  ro.observe(el);
  measure();
  if (reduce) { st.run = false; for (let i = 0; i < 60; i++) { spawnIn(); st.ps[st.ps.length - 1].t = Math.random(); } }
  requestAnimationFrame(frame);
  return {
    step(kind) { st.kind = kind; if (kind === "model" || kind === "output") st.pulse = 1; },
    play(on) { st.run = on && !reduce; },
    stop() { st.dead = true; ro.disconnect(); },
  };
}
