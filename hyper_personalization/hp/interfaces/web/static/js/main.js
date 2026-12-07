import { api, esc } from "./core/dom.js";
import { icon } from "./core/icons.js";
import { errorBox, loader } from "./core/ui.js";
import { renderHome } from "./home.js";
import { loadEngine } from "./engines/registry.js";

const side = document.getElementById("side");
const content = document.getElementById("content");
const crumbs = document.getElementById("crumbs");
const env = document.getElementById("env");
const shell = { platform: null, route: null, owner: "" };
try { shell.owner = localStorage.getItem("pdi-owner") || ""; } catch (e) { shell.owner = ""; }

export function setCrumbs(parts) {
  crumbs.innerHTML = parts.map((p, i) => (i === parts.length - 1 ? `<b>${esc(p)}</b>` : `<span>${esc(p)}</span><span class="sep">/</span>`)).join("");
}

export function setEnv(html) {
  env.innerHTML = html + `<button class="btn ghost" id="theme" title="Tema terang/gelap">${icon("screen")}</button>`;
  env.querySelector("#theme").onclick = () => {
    const r = document.documentElement;
    const dark = r.dataset.theme === "dark" || (!r.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
    r.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("pdi-theme", r.dataset.theme); } catch (e) { r.dataset.themeError = "1"; }
  };
}

export const go = (hash) => { if (location.hash === hash) route(); else location.hash = hash; };

function sidebar() {
  const p = shell.platform;
  const isSim = (shell.route || "").startsWith("/sim");
  const [eng] = isSim ? [] : (shell.route || "").split("/").slice(2);
  const members = (p.team?.members || []).map((m, i) => ({ ...m, no: i + 1 }));
  const owner = members.some((m) => m.name === shell.owner) ? shell.owner : "";
  const own = (e) => e.progress?.owner_no ? `own-${e.progress.owner_no}` : "";
  const mine = (e) => !owner || e.progress?.owner === owner;
  const item = (e) => `<a class="item ${eng === e.id ? "active" : ""}" href="#/engine/${e.id}" title="${esc(e.progress?.owner || "Belum ditetapkan")}">
      <span class="code ${own(e)}">${esc(e.code)}</span><span class="name">${esc(e.name)}</span><span class="dot st-${e.status}"></span></a>`;
  const group = (l) => {
    const list = p.engines.filter((e) => e.layer === l.id && !e.live && mine(e));
    if (!list.length) return "";
    const open = owner || list.some((e) => e.id === eng);
    return `<details class="lg" ${open ? "open" : ""}><summary>${esc(l.name)}<span>${p.engines.filter((e) => e.layer === l.id && mine(e)).length}</span></summary>${list.map(item).join("")}</details>`;
  };
  const chip = (m) => `<button class="own-f ${m ? `own-${m.no}` : ""} ${owner === (m ? m.name : "") ? "on" : ""}" data-owner="${m ? esc(m.name) : ""}">${esc(m ? m.name.split(" ")[0] : "Semua")}<b>${p.engines.filter((e) => !m || e.progress?.owner === m.name).length}</b></button>`;
  const ownerBar = members.length ? `<div class="own-bar">${chip(null)}${members.map(chip).join("")}</div>` : "";
  side.innerHTML = `<div class="logo" onclick="location.hash='#/'"><div class="mark">PDI</div><div><b>Decision Intelligence</b><small>PEPITO · Internal</small></div></div>
    <nav><a class="item ${!eng && !isSim ? "active" : ""}" href="#/">${icon("home", "")}<span class="name">Beranda platform</span></a>
      ${p.sim_world ? `<a class="item ${isSim ? "active" : ""}" href="#/sim">${icon("play", "")}<span class="name">Dunia Simulasi</span></a>` : ""}
      <div class="group">Mesin aktif</div>${p.engines.filter((e) => e.live && mine(e)).map(item).join("") || `<div class="side-empty">Tidak ada</div>`}
      <div class="group">Peta program</div>${ownerBar}${p.layers.map(group).join("")}</nav>
    <div class="foot">Semua keputusan berjalan di dalam batas governance.<br>Data internal · ${p.viewer?.can_edit === false ? "mode hanya-lihat" : "komputer server"}</div>`;
  side.querySelectorAll("svg").forEach((s) => { s.style.width = "18px"; s.style.height = "18px"; });
  side.querySelectorAll(".own-f").forEach((b) => b.addEventListener("click", () => {
    shell.owner = b.dataset.owner;
    try { localStorage.setItem("pdi-owner", shell.owner); } catch (e) { shell.owner = b.dataset.owner; }
    sidebar();
  }));
}

async function route() {
  shell.route = location.hash.replace(/^#/, "") || "/";
  try { shell.platform = await api("/api/platform"); } catch (e) { content.innerHTML = errorBox(e); return; }
  sidebar();
  const parts = shell.route.split("/").filter(Boolean);
  content.innerHTML = loader("Memuat");
  window.scrollTo(0, 0);
  try {
    if (parts[0] === "sim") {
      const mod = await import("./sim_world/index.js");
      await mod.render(content, { tab: parts[1], sub: parts[2], platform: shell.platform, setCrumbs, setEnv, go });
    } else if (parts[0] === "engine" && parts[1]) {
      const meta = shell.platform.engines.find((e) => e.id === parts[1]);
      if (!meta) throw new Error("Mesin tidak dikenal");
      const mod = await loadEngine(meta);
      await mod.render(content, { meta, tab: parts[2], platform: shell.platform, setCrumbs, setEnv, go });
    } else {
      await renderHome(content, { platform: shell.platform, setCrumbs, setEnv, go });
    }
  } catch (e) {
    content.innerHTML = errorBox(e);
  }
}

try { const t = localStorage.getItem("pdi-theme"); if (t) document.documentElement.dataset.theme = t; } catch (e) { document.documentElement.dataset.themeError = "1"; }
window.addEventListener("hashchange", route);
route();
