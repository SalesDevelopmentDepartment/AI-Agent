import { esc } from "./core/dom.js";
import { icon } from "./core/icons.js";

export const SUMMARY = [["uang", "Uang"], ["timeline", "Timeline"], ["akurasi", "Akurasi"], ["skenario", "Skenario"], ["integrasi", "Integrasi"]];
export const PLATFORM = [["data", "Data & kualitas"], ["governance", "Governance"], ["pemantauan", "Pemantauan"], ["nilai", "Buku besar nilai"], ["bukti", "Bukti"]];
const BASE = [["ringkasan", "Ringkasan"], ["model", "Model"], ["kandidat", "Kandidat"], ["audiens", "Audiens"], ["member", "Member"], ["riwayat", "Riwayat"]];
const EXTRA = { winback: [["segmen", "Segmen"]], complement: [["segmen", "Sumber & segmen"]], promotion: [["eksekusi", "Eksekusi"]] };

const ACTIONS = ["promotion", "winback", "complement", "bundle", "loyalty", "supplier", "availability"];
const RETIRED = ["discovery", "replenishment"];
const actions = (p) => (p.actions?.length ? p.actions : ACTIONS.filter((id) => !(p.retired || RETIRED).includes(id)));

export function engines(p) {
  return actions(p).map((id) => p.engines.find((e) => e.id === id)).filter(Boolean);
}

export function submenu(meta) {
  const extra = EXTRA[meta.id] || [];
  return [...BASE.slice(0, 1), ...(meta.id === "promotion" ? [] : extra), ...BASE.slice(1), ...(meta.id === "promotion" ? extra : [])];
}

export const slug = (meta) => meta.code.toLowerCase();

export function render(side, p, route, owner, onOwner) {
  const parts = route.split("/").filter(Boolean);
  const [area, a1, a2] = parts;
  const list = engines(p);
  const members = (p.team?.members || []).map((m, i) => ({ ...m, no: i + 1 }));
  const who = members.some((m) => m.name === owner) ? owner : "";
  const own = (e) => (e.progress?.owner_no ? `own-${e.progress.owner_no}` : "");
  const mine = (e) => !who || e.progress?.owner === who;
  const sub = (items, base, cur) => `<div class="sub">${items.map(([k, l]) => `<a href="${base}${k}" class="${cur === k ? "active" : ""}">${esc(l)}</a>`).join("")}</div>`;
  const engine = (e) => {
    const on = area === "mesin" && a1 === slug(e);
    return `<a class="item ${on ? "active" : ""}" href="#/mesin/${slug(e)}/ringkasan"><span class="code ${own(e)}">${esc(e.code)}</span><span class="name">${esc(e.name)}</span></a>
      ${on ? sub(submenu(e), `#/mesin/${slug(e)}/`, a2 || "ringkasan") : ""}`;
  };
  const planned = (e) => `<a class="item ${area === "engine" && a1 === e.id ? "active" : ""}" href="#/engine/${e.id}" title="${esc(e.progress?.owner || "Belum ditetapkan")}">
      <span class="code ${own(e)}">${esc(e.code)}</span><span class="name">${esc(e.name)}</span><span class="dot st-${e.status}"></span></a>`;
  const group = (l) => {
    const shown = new Set([...actions(p), ...(p.retired || RETIRED)]);
    const items = p.engines.filter((e) => e.layer === l.id && !shown.has(e.id) && mine(e));
    if (!items.length) return "";
    const open = who || items.some((e) => area === "engine" && e.id === a1);
    return `<details class="lg" ${open ? "open" : ""}><summary>${esc(l.name)}<span>${items.length}</span></summary>${items.map(planned).join("")}</details>`;
  };
  const chip = (m) => `<button class="own-f ${m ? `own-${m.no}` : ""} ${who === (m ? m.name : "") ? "on" : ""}" data-owner="${m ? esc(m.name) : ""}">${esc(m ? m.name.split(" ")[0] : "Semua")}<b>${p.engines.filter((e) => !m || e.progress?.owner === m.name).length}</b></button>`;
  const promo = p.engines.find((e) => e.id === "promotion" && e.live);
  side.innerHTML = `<div class="logo" onclick="location.hash='#/'"><div class="mark">PMH</div><div><b>Member Hub</b><small>Pepito · Internal</small></div></div>
    <nav>
      <a class="item ${!area ? "active" : ""}" href="#/">${icon("home", "")}<span class="name">Beranda</span></a>
      ${p.sim_world ? `<a class="item ${area === "ringkasan" ? "active" : ""}" href="#/ringkasan/uang">${icon("play", "")}<span class="name">Ringkasan</span></a>
        ${area === "ringkasan" ? sub(SUMMARY, "#/ringkasan/", a1 || "uang") : ""}` : ""}
      <div class="group"><a href="#/mesin" style="color:inherit">Mesin</a></div>
      ${list.map(engine).join("")}
      ${promo ? `<div class="group">Platform</div>${PLATFORM.map(([k, l]) => `<a class="item ${area === "platform" && a1 === k ? "active" : ""}" href="#/platform/${k}"><span class="name">${esc(l)}</span></a>`).join("")}` : ""}
      <div class="group">Peta program</div>${members.length ? `<div class="own-bar">${chip(null)}${members.map(chip).join("")}</div>` : ""}${p.layers.map(group).join("")}
    </nav>
    <div class="foot">Data internal · ${p.viewer?.can_edit === false ? "mode hanya-lihat" : "komputer server"}</div>`;
  side.querySelectorAll("nav > a svg").forEach((s) => { s.style.width = "18px"; s.style.height = "18px"; });
  side.querySelectorAll(".own-f").forEach((b) => b.addEventListener("click", () => onOwner(b.dataset.owner)));
}
