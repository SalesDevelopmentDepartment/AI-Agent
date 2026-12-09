import { api, esc } from "./core/dom.js";
import { icon } from "./core/icons.js";
import { errorBox, loader } from "./core/ui.js";
import { REAL, SIM, setScenario, setSource, simulation, source } from "./core/source.js";
import { renderHome } from "./home.js";
import { loadEngine } from "./engines/registry.js";
import { PLATFORM, engines, render as renderSide, slug } from "./sidebar.js";

const side = document.getElementById("side");
const content = document.getElementById("content");
const crumbs = document.getElementById("crumbs");
const env = document.getElementById("env");
const shell = { platform: null, route: null, owner: "" };
try { shell.owner = localStorage.getItem("pdi-owner") || ""; } catch (e) { shell.owner = ""; }

export function setCrumbs(parts) {
  crumbs.innerHTML = parts.map((p, i) => (i === parts.length - 1 ? `<b>${esc(p)}</b>` : `<span>${esc(p)}</span><span class="sep">/</span>`)).join("");
}

function themeButton() {
  env.insertAdjacentHTML("beforeend", `<button class="btn ghost" id="theme" title="Tema terang/gelap" aria-label="Ganti tema terang atau gelap">${icon("screen")}</button>`);
  env.querySelector("#theme").onclick = () => {
    const r = document.documentElement;
    const dark = r.dataset.theme === "dark" || (!r.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
    r.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("pdi-theme", r.dataset.theme); } catch (e) { r.dataset.themeError = "1"; }
  };
}

export function setEnv(html) {
  env.innerHTML = html;
  themeButton();
}

export const go = (hash) => { if (location.hash === hash) route(); else location.hash = hash; };

function sourceBar(sim) {
  const src = source();
  const tog = `<span class="src-tog"><button data-src="${SIM}" class="${src === SIM ? "on" : ""}">Simulasi</button><button data-src="${REAL}" class="${src === REAL ? "on" : ""}">Data nyata</button></span>`;
  const sel = src === SIM && sim.available
    ? `<select class="top-sel" id="scen" aria-label="Skenario">${sim.scenarios.scenarios.map((s) => `<option value="${esc(s.name)}" ${s.name === sim.scenario ? "selected" : ""}>${esc(s.label)}</option>`).join("")}</select>
       <span class="pill plain idle">Diperbarui ${esc(sim.world.generated_at)}</span>`
    : "";
  setEnv(`${tog}${sel}`);
  env.querySelectorAll("[data-src]").forEach((b) => { b.onclick = () => switchSource(b.dataset.src); });
  const scen = env.querySelector("#scen");
  if (scen) scen.onchange = () => { setScenario(scen.value); route(); };
}

function switchSource(v) {
  setSource(v);
  route();
}

function legacy(parts) {
  if (parts[0] === "sim") {
    const map = { ringkasan: "uang", putar: "timeline", bukti: "akurasi", skenario: "skenario", sambung: "integrasi" };
    if (parts[1] === "mesin") return parts[2] ? `#/mesin/${parts[2].toLowerCase()}/ringkasan` : "#/mesin";
    return `#/ringkasan/${map[parts[1]] || "uang"}`;
  }
  if (parts[0] === "engine" && parts[1]) {
    const meta = engines(shell.platform).find((e) => e.id === parts[1]);
    if (meta) return `#/mesin/${slug(meta)}/${parts[2] || "ringkasan"}`;
  }
  return null;
}

async function route() {
  shell.route = location.hash.replace(/^#/, "") || "/";
  try { shell.platform = await api("/api/platform"); } catch (e) { content.innerHTML = errorBox(e); return; }
  const parts = shell.route.split("/").filter(Boolean);
  const moved = legacy(parts);
  if (moved) { location.replace(moved); return; }
  renderSide(side, shell.platform, shell.route, shell.owner, (o) => {
    shell.owner = o;
    try { localStorage.setItem("pdi-owner", o); } catch (e) { shell.owner = o; }
    renderSide(side, shell.platform, shell.route, shell.owner, () => null);
  });
  content.innerHTML = loader("Memuat");
  document.querySelector(".main")?.scrollTo(0, 0);
  const base = { platform: shell.platform, parts, setCrumbs, setEnv, go, switchSource };
  try {
    if (parts[0] === "ringkasan" || parts[0] === "mesin") {
      const sim = shell.platform.sim_world ? await simulation() : { available: false };
      sourceBar(sim);
      const ctx = { ...base, source: source(), sim };
      const mod = parts[0] === "ringkasan" ? await import("./pages/ringkasan.js") : await import("./pages/mesin.js");
      await mod.render(content, ctx);
    } else if (parts[0] === "orkestrasi") {
      const mod = await import("./pages/orkestrasi.js");
      await mod.render(content, base);
    } else if (parts[0] === "hub") {
      const mod = await import("./pages/hub.js");
      await mod.render(content, base);
    } else if (parts[0] === "platform") {
      const key = { simulasi: "governance", assurance: "pemantauan" }[parts[1]] || parts[1];
      const item = PLATFORM.find((p) => p[0] === key) || PLATFORM[0];
      setEnv(`<span class="pill info">Data nyata</span>`);
      const mod = await import("./pages/mesin.js");
      await mod.renderPlatform(content, { ...base, parts: ["platform", item[0]] }, item[1]);
    } else if (parts[0] === "engine" && parts[1]) {
      const meta = shell.platform.engines.find((e) => e.id === parts[1]);
      if (!meta) throw new Error("Mesin tidak dikenal");
      const mod = await loadEngine({ ...meta, live: false });
      await mod.render(content, { ...base, meta, tab: parts[2] });
    } else {
      await renderHome(content, base);
    }
  } catch (e) {
    content.innerHTML = errorBox(e);
  }
}

try { const t = localStorage.getItem("pdi-theme"); if (t) document.documentElement.dataset.theme = t; } catch (e) { document.documentElement.dataset.themeError = "1"; }
function setSide(off) {
  document.body.classList.toggle("side-off", off);
  try { localStorage.setItem("pdi-side", off ? "off" : "on"); } catch (e) { document.body.dataset.sideError = "1"; }
}
try { setSide(localStorage.getItem("pdi-side") === "off"); } catch (e) { document.body.dataset.sideError = "1"; }
document.getElementById("side-tog")?.addEventListener("click", () => setSide(!document.body.classList.contains("side-off")));
window.addEventListener("hashchange", route);
document.addEventListener("pointermove", (e) => {
  const k = e.target.closest?.(".kpi");
  if (!k) return;
  const r = k.getBoundingClientRect();
  k.style.setProperty("--mx", `${e.clientX - r.left}px`);
  k.style.setProperty("--my", `${e.clientY - r.top}px`);
});
route();
