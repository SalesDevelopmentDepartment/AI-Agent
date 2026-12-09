import { esc } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { PROGRAMS, candidates, history } from "./hub_data.js";
import { KIND, freq, rpShort, signed, track } from "./hub_views.js";

function weigh(m) {
  const cand = candidates(m);
  const top = Math.max(1, ...cand.map((c) => Math.abs(c.value)));
  const bar = (c) => {
    const w = (50 * Math.abs(c.value)) / top;
    return c.value >= 0 ? `<i class="pos ${c.chosen ? "on" : ""}" style="left:50%;width:${w}%"></i>` : `<i class="neg" style="left:${50 - w}%;width:${w}%"></i>`;
  };
  return `<div class="pm-weigh">${cand.map((c) => `<div class="pm-w ${c.chosen ? "on" : ""}">
      <span class="pm-wn">${c.chosen ? icon("check") : ""}<b>${esc(c.name)}</b><small>${esc(c.note)}</small></span>
      <span class="pm-wb"><span class="pm-axis"></span>${bar(c)}</span>
      <span class="pm-wv">${signed(c.value)}</span></div>`).join("")}</div>`;
}

function weeks(m) {
  const hist = history(m).slice().reverse();
  const cls = (h) => (h.decision === "PEMBANDING" ? "ctrl" : h.decision !== "DIBERI" ? "hold" : h.result === "Dipakai" ? "used" : "give");
  const tip = (h) => `${h.label}: ${h.offer} · ${h.result}${h.value ? ` · ${signed(h.value)}` : ""}`;
  return `<div class="pm-weeks">${hist.map((h) => `<span class="pm-wk"><i class="${cls(h)}" title="${esc(tip(h))}"></i><small>${esc(h.label)}</small></span>`).join("")}</div>
    <div class="pm-wkey"><span><i class="used"></i>Dipakai</span><span><i class="give"></i>Belum dipakai</span><span><i class="hold"></i>Tidak diberi</span></div>
    <div class="pm-hist">${hist.slice().reverse().map((h) => `<div><span>${esc(h.label)}</span><b>${esc(h.offer)}</b><em>${esc(h.result)}</em><strong>${h.value ? signed(h.value) : ""}</strong></div>`).join("")}</div>`;
}

export function detail(m, sheet) {
  if (!m) return `<div class="pm-pane-empty">${icon("users")}<b>Pilih member</b><span>Klik satu member untuk melihat alasan dan riwayatnya.</span></div>`;
  const k = KIND[m.decision];
  const fact = (l, v) => `<div><dt>${l}</dt><dd>${v}</dd></div>`;
  return `<div class="pm-dh"><div><small>${esc(m.store)} · ${esc(m.storeName)}</small><h3>${esc(m.id)}</h3></div>
      ${sheet ? `<button type="button" class="pm-x" data-close="1" aria-label="Tutup">${icon("x")}</button>` : ""}</div>
    <div class="pm-dtrack">${track(m.stage, true)}</div>
    <dl class="pm-facts">${fact("Biasanya", esc(m.mission))}${fact("Datang", freq(m.visits))}${fact("Per kunjungan", `±${rpShort(m.basket)}`)}
      ${fact("Paling sering beli", esc(m.fav.join(", ")))}${fact("Dibeli di tempat lain", esc(m.gap))}</dl>
    <section class="pm-block"><h4>Keputusan minggu ini</h4>
      <div class="pm-dec"><span class="pm-dot ${k.key}"></span><div><b>${esc(m.offer)}</b>
        <small>${esc(k.long)}${m.prog ? ` · ${esc(PROGRAMS[m.prog].name)}` : ""}</small></div></div>
      <p>${esc(m.why)}</p></section>
    ${m.decision === "PEMBANDING" ? "" : `<section class="pm-block"><h4>Pilihan yang ditimbang mesin</h4><p class="pm-cap">Perkiraan nilai bersih per pilihan. Bar ke kanan menguntungkan, ke kiri merugikan.</p>${weigh(m)}
      ${m.prog ? "" : `<p class="pm-note">Tidak ada pilihan yang menguntungkan, jadi member ini tidak diberi apa-apa.</p>`}</section>`}
    <section class="pm-block"><h4>8 minggu terakhir</h4>${weeks(m)}</section>`;
}
