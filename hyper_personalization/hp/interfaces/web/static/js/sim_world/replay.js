import { esc, fmtDate, num, rpShort } from "../core/dom.js";
import { card, pageHead, table } from "../core/ui.js";
import { nameOf } from "./summary.js";

let play = null;

function stage(k, n, d, real) {
  return `<div class="st ${real ? "real" : ""}"><div class="k">${esc(k)}</div><div class="n">${n}</div><div class="d">${d}</div>
    <span class="tag ${real ? "r" : "s"}">${real ? "NYATA" : "REKAAN"}</span></div>`;
}

function pipe(w, i) {
  const day = w.timeline[i], t = day.total;
  const prev = i > 0 ? w.timeline[i - 1].date : "0000";
  const decided = w.events.filter((e) => e.date > prev && e.date <= day.date && e.tone !== "muted").length;
  const proj = w.projection && day.date > w.projection.data_end;
  return `<div class="pipe">
    ${proj ? stage("Data PEPITO", "Proyeksi", `Belanja nyata s.d. ${esc(fmtDate(w.projection.data_end))}, setelahnya pola belanja member diputar ke depan`, false)
      : stage("Data PEPITO", "Transaksi", `Belanja member nyata s.d. ${esc(fmtDate(day.date))}`, true)}
    ${stage("Mesin", num(decided), "Keputusan sejak langkah sebelumnya", true)}
    ${stage("App", num(t.delivered), `Penawaran terkirim · ${num(t.viewed)} dilihat`, false)}
    ${stage("Member", num(t.incremental), `Belanja karena penawaran · ${num(t.subsidized)} memang akan belanja`, false)}
    ${stage("POS", esc(rpShort(t.cost_rp)), `${num(t.redeemed)} voucher dipakai, biaya promosi`, false)}
    ${stage("Evaluasi", esc(rpShort(t.true_net_rp)), "Kontribusi bersih kumulatif", true)}
  </div>`;
}

function events(w, i) {
  const day = w.timeline[i];
  const prev = i > 0 ? w.timeline[i - 1].date : "0000";
  const list = w.events.filter((e) => e.date <= day.date && e.tone !== "muted").slice(-40).reverse();
  if (!list.length) return `<div class="empty">Belum ada keputusan mesin sampai tanggal ini.</div>`;
  return `<div class="evlist">${list.map((e) => `<div class="ev ${e.tone} ${e.date > prev ? "now" : ""}">
    <span class="small muted">${esc(fmtDate(e.date))}</span><span class="code">${esc(e.program)}</span><span class="t">${esc(e.text)}</span></div>`).join("")}</div>`;
}

function programs(w, i) {
  const rows = Object.entries(w.timeline[i].programs).map(([code, m]) => ({ code, ...m }));
  if (!rows.length) return `<div class="empty">Belum ada penawaran terkirim.</div>`;
  return table(rows, [
    { label: "Mesin", render: (r) => `<b>${esc(r.code)}</b> <span class="muted small">${esc(nameOf(w, r.code))}</span>` },
    { label: "Penawaran", num: true, render: (r) => num(r.vouchers) },
    { label: "Dilihat", num: true, render: (r) => num(r.viewed) },
    { label: "Dipakai", num: true, render: (r) => num(r.redeemed) },
    { label: "Karena penawaran", num: true, render: (r) => num(r.incremental) },
    { label: "Biaya", num: true, render: (r) => esc(rpShort(r.cost_rp)) },
    { label: "Kontribusi bersih", num: true, render: (r) => esc(rpShort(r.true_net_rp)) },
  ]);
}

export async function render(root, ctx) {
  const w = ctx.world;
  const n = w.timeline.length;
  if (!n) { root.innerHTML = `<div class="empty">Belum ada lini masa.</div>`; return; }
  clearInterval(play);
  root.innerHTML = `${pageHead("Apa yang dilakukan mesin dari minggu ke minggu?", "Putar ulang dunia simulasi")}
    <div class="card"><div class="player">
      <button class="btn" id="pl">Putar</button>
      <input type="range" id="sl" min="0" max="${n - 1}" value="${ctx.presenting ? 0 : n - 1}" aria-label="Tanggal">
      <span class="date" id="dt"></span></div></div>
    <div class="mt" id="pp"></div>
    <div class="mt" id="pg"></div><div class="mt" id="pe"></div>`;
  const sl = root.querySelector("#sl"), pl = root.querySelector("#pl");
  const draw = () => {
    const i = Number(sl.value);
    root.querySelector("#dt").textContent = fmtDate(w.timeline[i].date);
    root.querySelector("#pp").innerHTML = pipe(w, i);
    root.querySelector("#pe").innerHTML = card("Keputusan mesin", events(w, i), { help: "Baris yang disorot terjadi sejak langkah sebelumnya." });
    root.querySelector("#pg").innerHTML = card("Per mesin sampai tanggal ini", programs(w, i));
  };
  const stop = () => { clearInterval(play); play = null; pl.textContent = "Putar"; };
  const start = () => {
    if (Number(sl.value) >= n - 1) sl.value = 0;
    pl.textContent = "Jeda";
    play = setInterval(() => {
      if (!document.body.contains(sl)) { clearInterval(play); return; }
      if (Number(sl.value) >= n - 1) { stop(); return; }
      sl.value = Number(sl.value) + 1;
      draw();
    }, ctx.presenting ? Math.max(400, 50000 / n) : 900);
  };
  sl.oninput = () => { stop(); draw(); };
  pl.onclick = () => (play ? stop() : start());
  draw();
  if (ctx.presenting) start();
}
