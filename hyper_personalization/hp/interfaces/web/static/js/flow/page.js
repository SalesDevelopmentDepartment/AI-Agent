import { esc } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { bindFlow, countsFrom, flowCard } from "./flow.js";
import { specFor } from "./specs.js";

const STATUS = { shadow: "Aktif · shadow", built: "Sudah dibangun", partial: "Sebagian dibangun", planned: "Direncanakan", deferred: "Ditunda" };

function facts(meta, spec) {
  const fact = (ic, label, value) => `<div class="wk-fact"><span class="wk-fi">${icon(ic)}</span><div><small>${label}</small><b>${esc(value || "—")}</b></div></div>`;
  return `<div class="wk-facts">
    <div class="wk-decide"><small>Keputusan yang dikeluarkan</small><p>${esc(spec.decides || meta.summary)}</p></div>
    <div class="wk-fgrid">${fact("clock", "Irama", spec.cadence)}${fact("target", "Ukuran keberhasilan", spec.outcome || meta.metric)}
      ${fact("flag", "Status", STATUS[meta.status] || meta.status)}${fact("send", "Kanal", meta.channel)}</div></div>`;
}

function list(items, ic, empty) {
  if (!items?.length) return `<p class="wk-empty">${esc(empty)}</p>`;
  return `<ul class="wk-list">${items.map((x) => `<li><span>${icon(ic)}</span>${esc(x)}</li>`).join("")}</ul>`;
}

export function howSection(meta, all = []) {
  const byId = Object.fromEntries(all.map((e) => [e.id, e]));
  const spec = specFor(meta);
  const built = meta.built || [];
  const wait = [...(meta.pending || []), ...(meta.blocked || [])];
  return `<div class="wk">
    ${facts(meta, spec)}
    ${spec.steps.length ? flowCard(spec, countsFrom(meta)) : ""}
    <div class="wk-grid">
      <section class="wk-card"><h3>${icon("alert")}Kapan mesin tidur</h3><p class="wk-sub">Mesin memilih tidak bertindak daripada mengambil keputusan dengan dasar yang lemah.</p>
        ${list(spec.sleeps, "lock", "Tidak ada kondisi tidur khusus.")}</section>
      <section class="wk-card"><h3>${icon("db")}Dibangun dari</h3><p class="wk-sub">Data dan modul yang menjadi bahan keputusan.</p>
        ${list(meta.inputs, "db", "—")}${meta.deps?.length ? `<div class="wk-deps">${meta.deps.map((d) => `<a href="#/engine/${esc(d)}"><b>${esc(byId[d]?.code || d)}</b>${esc(byId[d]?.name || "")}</a>`).join("")}</div>` : ""}</section>
    </div>
    <section class="wk-card"><details ${built.length <= 6 ? "open" : ""}><summary><h3>${icon("check")}Yang sudah dibangun <span>${built.length}</span></h3></summary>
      ${list(built, "check", "Belum ada komponen yang dibangun.")}</details>
      ${wait.length ? `<div class="wk-wait"><h4>${icon("clock")}Masih menunggu</h4>${list(wait, "clock", "")}</div>` : ""}</section>
  </div>`;
}

export function bindHow(root, meta) {
  const spec = specFor(meta);
  if (spec.steps.length) bindFlow(root, spec, countsFrom(meta));
}

export function renderHow(root, meta, all = []) {
  root.innerHTML = howSection(meta, all);
  bindHow(root, meta);
}
