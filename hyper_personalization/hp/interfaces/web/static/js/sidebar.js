import { esc } from "./core/dom.js";
import { icon } from "./core/icons.js";

export const SUMMARY = [["uang", "Uang"], ["timeline", "Timeline"], ["akurasi", "Akurasi"], ["skenario", "Skenario"], ["integrasi", "Integrasi"]];
export const PLATFORM = [["data", "Data & kualitas"], ["governance", "Governance"], ["pemantauan", "Pemantauan"], ["nilai", "Buku besar nilai"], ["bukti", "Bukti"]];
const BASE = [["ringkasan", "Ringkasan"], ["cara", "Cara kerja"], ["model", "Model"], ["kandidat", "Kandidat"], ["audiens", "Audiens"], ["member", "Member"], ["riwayat", "Riwayat"]];
const EXTRA = { winback: [["segmen", "Segmen"]], complement: [["segmen", "Sumber & segmen"]], promotion: [["eksekusi", "Eksekusi"]] };

const ACTIONS = ["promotion", "winback", "complement", "bundle", "loyalty", "supplier", "availability"];
const RETIRED = ["discovery", "replenishment"];
const actions = (p) => (p.actions?.length ? p.actions : ACTIONS.filter((id) => !(p.retired || RETIRED).includes(id)));

export function engines(p) {
  return actions(p).map((id) => p.engines.find((e) => e.id === id)).filter(Boolean);
}

export function submenu(meta) {
  const extra = EXTRA[meta.id] || [];
  return [...BASE.slice(0, 2), ...(meta.id === "promotion" ? [] : extra), ...BASE.slice(2), ...(meta.id === "promotion" ? extra : [])];
}

export const slug = (meta) => meta.code.toLowerCase();

const PLATFORM_ICON = { data: "db", governance: "scale", pemantauan: "gauge", nilai: "wallet", bukti: "flag" };
const CHEV = `<svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>`;

function opened(key, fallback) {
  try { const v = localStorage.getItem(`pdi-sec-${key}`); return v === null ? fallback : v === "1"; } catch (e) { return fallback; }
}

export function render(side, p, route, owner, onOwner) {
  const parts = route.split("/").filter(Boolean);
  const [area, a1, a2] = parts;
  const list = engines(p);
  const members = (p.team?.members || []).map((m, i) => ({ ...m, no: i + 1 }));
  const who = members.some((m) => m.name === owner) ? owner : "";
  const own = (e) => (e.progress?.owner_no ? `own-${e.progress.owner_no}` : "");
  const mine = (e) => !who || e.progress?.owner === who;
  const link = (href, on, ic, label, extra = "") => `<a class="item ${on ? "active" : ""}" href="${href}" title="${esc(label)}">${ic}<span class="name">${esc(label)}</span>${extra}</a>`;
  const sub = (items, base, cur) => `<div class="sub">${items.map(([k, l]) => `<a href="${base}${k}" class="${cur === k ? "active" : ""}">${esc(l)}</a>`).join("")}</div>`;
  const code = (e) => `<span class="code ${own(e)}">${esc(e.code)}</span>`;
  const engine = (e) => {
    const on = area === "mesin" && a1 === slug(e);
    return link(`#/mesin/${slug(e)}/ringkasan`, on, code(e), e.name) + (on ? sub(submenu(e), `#/mesin/${slug(e)}/`, a2 || "ringkasan") : "");
  };
  const planned = (e) => link(`#/engine/${e.id}`, area === "engine" && a1 === e.id, code(e), e.name, `<span class="dot st-${e.status}" title="${esc(e.status)}"></span>`);
  const group = (l) => {
    const shown = new Set([...actions(p), ...(p.retired || RETIRED)]);
    const items = p.engines.filter((e) => e.layer === l.id && !shown.has(e.id) && mine(e));
    if (!items.length) return "";
    const open = who || items.some((e) => area === "engine" && e.id === a1);
    return `<details class="lg" ${open ? "open" : ""}><summary>${CHEV}<span class="lg-n">${esc(l.name)}</span><span class="lg-c">${items.length}</span></summary>${items.map(planned).join("")}</details>`;
  };
  const sec = (key, title, body, fallback, count = "") => `<details class="sec" data-sec="${key}" ${opened(key, fallback) ? "open" : ""}>
    <summary class="group"><span>${esc(title)}</span>${count ? `<em>${count}</em>` : ""}${CHEV}</summary><div class="sec-b">${body}</div></details>`;
  const chip = (m) => `<button class="own-f ${m ? `own-${m.no}` : ""} ${who === (m ? m.name : "") ? "on" : ""}" data-owner="${m ? esc(m.name) : ""}">${esc(m ? m.name.split(" ")[0] : "Semua")}<b>${p.engines.filter((e) => !m || e.progress?.owner === m.name).length}</b></button>`;
  const promo = p.engines.find((e) => e.id === "promotion" && e.live);
  const ic = (n) => icon(n, "ic");
  const onMap = area === "engine";
  side.innerHTML = `<div class="logo" onclick="location.hash='#/'"><div class="mark">PMH</div><div><b>Member Hub</b><small>Pepito · Internal</small></div></div>
    <nav>
      <div class="main-nav">
        ${link("#/", !area, ic("home"), "Beranda")}
        ${link("#/hub", area === "hub", ic("users"), "Personalisasi Member")}
        ${link("#/orkestrasi", area === "orkestrasi", ic("layers"), "Orkestrasi Keputusan")}
        ${p.sim_world ? link("#/ringkasan/uang", area === "ringkasan", ic("play"), "Ringkasan simulasi") + (area === "ringkasan" ? sub(SUMMARY, "#/ringkasan/", a1 || "uang") : "") : ""}
      </div>
      ${sec("mesin", "Mesin aksi", `${list.map(engine).join("")}<a class="more" href="#/mesin">Lihat semua mesin</a>`, true, list.length)}
      ${promo ? sec("platform", "Platform", PLATFORM.map(([k, l]) => link(`#/platform/${k}`, area === "platform" && a1 === k, ic(PLATFORM_ICON[k] || "grid"), l)).join(""), true) : ""}
      ${sec("peta", "Peta program", `${members.length ? `<div class="own-bar">${chip(null)}${members.map(chip).join("")}</div>` : ""}${p.layers.map(group).join("")}`, onMap || !!who, p.engines.length)}
    </nav>
    <div class="foot"><span class="live"></span>Data internal · ${p.viewer?.can_edit === false ? "mode hanya-lihat" : "komputer server"}</div>`;
  side.querySelectorAll("details.sec").forEach((d) => d.addEventListener("toggle", () => {
    try { localStorage.setItem(`pdi-sec-${d.dataset.sec}`, d.open ? "1" : "0"); } catch (e) { d.dataset.err = "1"; }
  }));
  side.querySelectorAll(".own-f").forEach((b) => b.addEventListener("click", () => onOwner(b.dataset.owner)));
  side.querySelector(".item.active")?.scrollIntoView({ block: "nearest" });
}
