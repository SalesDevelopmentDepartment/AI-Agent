import { esc, fmtDate } from "../core/dom.js";
import { errorBox, loader } from "../core/ui.js";
import { REAL } from "../core/source.js";
import { SUMMARY } from "../sidebar.js";
import { icon } from "../core/icons.js";

const PAGES = { uang: [() => import("../sim_world/summary.js"), 30], timeline: [() => import("../sim_world/replay.js"), 60],
  akurasi: [() => import("../sim_world/proof.js"), 30], skenario: [() => import("../sim_world/scenarios.js"), 25],
  integrasi: [() => import("../sim_world/connect.js"), 25] };
let timer = null;

const presenting = () => { try { return sessionStorage.getItem("sim-present") === "1"; } catch (e) { return false; } };

function setPresent(on) {
  try { sessionStorage.setItem("sim-present", on ? "1" : "0"); } catch (e) { document.body.dataset.presentError = "1"; }
  document.body.classList.toggle("present", on);
  if (on && document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(() => null);
  if (!on && document.fullscreenElement) document.exitFullscreen().catch(() => null);
}

export const illustrative = (world) => world && world.label === "ILUSTRASI";
const tabsFor = (world) => SUMMARY.filter(([k]) => !(illustrative(world) && k === "akurasi"));

export function subtitle(world) {
  const pr = world.projection;
  if (illustrative(world)) {
    return [pr ? `Data member nyata s.d. ${esc(fmtDate(pr.data_end))}` : "", "respons member memakai asumsi terbuka", "bukan hasil run mesin"]
      .filter(Boolean).join(" · ");
  }
  return [`Transaksi nyata${pr ? ` s.d. ${esc(fmtDate(pr.data_end))}` : ""}`, pr ? `proyeksi s.d. ${esc(fmtDate(pr.until))}` : "",
    pr && pr.adoption ? `member App ${pr.adoption.factor}×` : "", "respons member disimulasikan"].filter(Boolean).join(" · ");
}

export async function render(root, ctx) {
  clearTimeout(timer);
  let key = PAGES[ctx.parts[1]] ? ctx.parts[1] : "uang";
  const label = (SUMMARY.find((s) => s[0] === key) || [key, key])[1];
  ctx.setCrumbs(["Member Hub", "Ringkasan", label]);
  document.body.classList.toggle("present", presenting());
  if (ctx.source === REAL) {
    root.innerHTML = `<div class="card" style="max-width:640px"><div class="card-h"><h3>Ringkasan</h3></div>
      <div class="small muted" style="margin-bottom:12px">Tersedia di mode Simulasi sampai App tersambung</div>
      <button class="btn" data-source="simulasi">Beralih ke Simulasi</button></div>`;
    root.querySelector("[data-source]").onclick = () => ctx.switchSource("simulasi");
    return;
  }
  const sim = ctx.sim;
  if (!sim.available) {
    root.innerHTML = `<div class="card" style="max-width:640px"><div class="card-h"><h3>Belum ada data simulasi</h3></div><pre class="small">uv run hp sim-world-build</pre></div>`;
    return;
  }
  const shown = tabsFor(sim.world);
  if (!shown.some(([k]) => k === key)) key = "uang";
  const tabs = shown.map(([k, l]) => `<a href="#/ringkasan/${k}" class="${k === key ? "on" : ""}" ${k === key ? 'aria-current="page"' : ""}>${esc(l)}</a>`).join("");
  root.innerHTML = `<div class="rk"><header class="rk-head"><div><span class="rk-tag ${illustrative(sim.world) ? "ilus" : ""}"><i></i>${illustrative(sim.world) ? "Ilustrasi" : "Simulasi"} · ${esc(sim.world.scenario_label || sim.scenario)}</span>
      <h1>Ringkasan simulasi</h1><p>${subtitle(sim.world)}</p></div>
      <button class="rk-present" id="present" type="button">${icon("screen")}${presenting() ? "Keluar presentasi" : "Mode presentasi"}</button></header>
    <nav class="rk-tabs" aria-label="Bagian ringkasan">${tabs}</nav>
    <div id="page" class="rk-page"></div></div>`;
  root.querySelector("#present").onclick = () => { setPresent(!presenting()); render(root, ctx); };
  const page = root.querySelector("#page");
  page.innerHTML = loader("Memuat");
  try {
    const mod = await PAGES[key][0]();
    await mod.render(page, { ...ctx, world: sim.world, scenarios: sim.scenarios, store: sim.store, scenario: sim.scenario,
      presenting: presenting() });
  } catch (e) {
    page.innerHTML = errorBox(e);
  }
  if (presenting()) {
    const keys = shown.map((s) => s[0]);
    const next = keys[(keys.indexOf(key) + 1) % keys.length];
    timer = setTimeout(() => { if (location.hash.startsWith("#/ringkasan")) ctx.go(`#/ringkasan/${next}`); }, PAGES[key][1] * 1000);
  }
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && presenting()) { setPresent(false); clearTimeout(timer); }
});
document.addEventListener("fullscreenchange", () => {
  if (!document.fullscreenElement && presenting()) { setPresent(false); clearTimeout(timer); }
});
