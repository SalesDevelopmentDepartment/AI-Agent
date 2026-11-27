import { api, esc } from "./core/dom.js";
import { icon } from "./core/icons.js";
import { errorBox, loader } from "./core/ui.js";
import { renderHome } from "./home.js";
import { loadEngine } from "./engines/registry.js";

const side = document.getElementById("side");
const content = document.getElementById("content");
const crumbs = document.getElementById("crumbs");
const env = document.getElementById("env");
const shell = { platform: null, route: null };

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
  const [eng] = (shell.route || "").split("/").slice(2);
  const item = (e) => `<a class="item ${eng === e.id ? "active" : ""}" href="#/engine/${e.id}">
      <span class="code">${esc(e.code)}</span><span class="name">${esc(e.name)}</span><span class="dot st-${e.status}"></span></a>`;
  const group = (l) => {
    const list = p.engines.filter((e) => e.layer === l.id && !e.live);
    const open = list.some((e) => e.id === eng);
    return `<details class="lg" ${open ? "open" : ""}><summary>${esc(l.name)}<span>${p.engines.filter((e) => e.layer === l.id).length}</span></summary>${list.map(item).join("")}</details>`;
  };
  side.innerHTML = `<div class="logo" onclick="location.hash='#/'"><div class="mark">PDI</div><div><b>Decision Intelligence</b><small>PEPITO · Internal</small></div></div>
    <nav><a class="item ${!eng ? "active" : ""}" href="#/">${icon("home", "")}<span class="name">Beranda platform</span></a>
      <div class="group">Mesin aktif</div>${p.engines.filter((e) => e.live).map(item).join("")}
      <div class="group">Peta program</div>${p.layers.map(group).join("")}</nav>
    <div class="foot">Semua keputusan berjalan di dalam batas governance.<br>Data internal · ${p.viewer?.can_edit === false ? "mode hanya-lihat" : "komputer server"}</div>`;
  side.querySelectorAll("svg").forEach((s) => { s.style.width = "18px"; s.style.height = "18px"; });
}

async function route() {
  shell.route = location.hash.replace(/^#/, "") || "/";
  try { shell.platform = await api("/api/platform"); } catch (e) { content.innerHTML = errorBox(e); return; }
  sidebar();
  const parts = shell.route.split("/").filter(Boolean);
  content.innerHTML = loader("Memuat");
  window.scrollTo(0, 0);
  try {
    if (parts[0] === "engine" && parts[1]) {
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
