import { api, esc, fmtDate } from "../core/dom.js";
import { errorBox, loader } from "../core/ui.js";

export const TABS = [
  ["ringkasan", "Ringkasan uang", () => import("./summary.js"), 30],
  ["putar", "Putar ulang", () => import("./replay.js"), 60],
  ["mesin", "Di dalam mesin", () => import("./engines.js"), 25],
  ["member", "Perjalanan member", () => import("./members.js"), 30],
  ["bukti", "Kebenaran vs taksiran", () => import("./proof.js"), 30],
  ["skenario", "Skenario & asumsi", () => import("./scenarios.js"), 25],
  ["sambung", "Saat tersambung nanti", () => import("./connect.js"), 25],
];
const cache = {};
let timer = null;

function store(scenario) {
  const q = scenario ? `?scenario=${encodeURIComponent(scenario)}` : "";
  return {
    world: () => (cache["w" + q] ??= api(`/api/sim/world${q}`)),
    members: () => (cache["m" + q] ??= api(`/api/sim/members${q}`)),
    scenarios: () => (cache.s ??= api("/api/sim/scenarios")),
  };
}

const presenting = () => { try { return sessionStorage.getItem("sim-present") === "1"; } catch (e) { return false; } };
function setPresent(on) {
  try { sessionStorage.setItem("sim-present", on ? "1" : "0"); } catch (e) { document.body.dataset.presentError = "1"; }
  document.body.classList.toggle("present", on);
  if (on && document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(() => null);
  if (!on && document.fullscreenElement) document.exitFullscreen().catch(() => null);
}

function scenarioOf() {
  try { return sessionStorage.getItem("sim-scenario") || ""; } catch (e) { return ""; }
}

function empty(root) {
  root.innerHTML = `<div class="card" style="max-width:720px;margin:30px auto"><div class="card-h"><h3>Dunia simulasi belum dibangun</h3></div>
    <p class="small muted">Jalankan salah satu perintah berikut di komputer mesin, lalu muat ulang halaman ini:</p>
    <pre class="small">uv run hp sim-world-replay --start 2026-06-01 --end 2026-11-30 --scenario dasar --scenario pesimis --scenario optimis --scenario nol</pre>
    <p class="small muted">atau, bila run harian simulasi sudah berjalan: <code>uv run hp sim-world-build</code></p></div>`;
}

export async function render(root, ctx) {
  clearTimeout(timer);
  const tab = TABS.find((t) => t[0] === ctx.tab) || TABS[0];
  ctx.setCrumbs(["Decision Intelligence", "Dunia Simulasi", tab[1]]);
  document.body.classList.toggle("present", presenting());
  let sc;
  try { sc = await store().scenarios(); } catch (e) { root.innerHTML = errorBox(e); return; }
  if (!sc.available) { ctx.setEnv(`<span class="sim-flag">SIMULASI</span>`); empty(root); return; }
  const names = sc.scenarios.map((s) => s.name);
  const chosen = names.includes(scenarioOf()) ? scenarioOf() : (names.includes("dasar") ? "dasar" : names[0]);
  const st = store(chosen);
  const world = await st.world();
  const pr = world.projection;
  ctx.setEnv(`<span class="sim-flag">SIMULASI</span>` + (pr
    ? `<span class="pill plain idle">Data nyata s.d. ${esc(fmtDate(pr.data_end))} · proyeksi s.d. ${esc(fmtDate(pr.until))}${pr.adoption ? ` · member App ${pr.adoption.factor}×` : ""}</span>`
    : `<span class="pill plain idle">Data s.d. ${esc(fmtDate(world.as_of))}</span>`));
  root.innerHTML = `
    <div class="engine-head"><div class="tile">SIM</div>
      <div><h1>Dunia Simulasi</h1><p>Mesin berjalan di atas data transaksi nyata PEPITO${pr ? ` sampai ${esc(fmtDate(pr.data_end))}, lalu di atas proyeksi belanja member sampai ${esc(fmtDate(pr.until))}` : ""}.${pr && pr.adoption ? ` Skenario ini menambah member App rekaan sehingga jumlahnya ${pr.adoption.factor}× member nyata.` : ""} App, POS, dan respons member adalah rekaan, sehingga angka uang adalah perkiraan dengan asumsi, bukan hasil kampanye nyata.</p></div></div>
    <div class="sim-bar">
      <label class="small muted" for="sim-sc">Skenario perilaku member</label>
      <select id="sim-sc">${sc.scenarios.map((s) => `<option value="${esc(s.name)}" ${s.name === chosen ? "selected" : ""}>${esc(s.label)}</option>`).join("")}</select>
      <span class="small muted">Disusun ${esc(world.generated_at)}</span>
      <span style="flex:1"></span>
      <button class="btn ghost" id="sim-present">${presenting() ? "Keluar mode presentasi" : "Mode presentasi"}</button>
    </div>
    <div class="tabs">${TABS.map((t) => `<a href="#/sim/${t[0]}" class="${t === tab ? "active" : ""}">${esc(t[1])}</a>`).join("")}</div>
    <div id="page"></div>`;
  root.querySelector("#sim-sc").onchange = (e) => {
    try { sessionStorage.setItem("sim-scenario", e.target.value); } catch (err) { root.dataset.err = "1"; }
    render(root, ctx);
  };
  root.querySelector("#sim-present").onclick = () => { setPresent(!presenting()); render(root, ctx); };
  const page = root.querySelector("#page");
  page.innerHTML = loader("Menyusun tampilan");
  try {
    const mod = await tab[2]();
    await mod.render(page, { ...ctx, world, scenarios: sc, store: st, scenario: chosen, presenting: presenting() });
  } catch (e) {
    page.innerHTML = errorBox(e);
  }
  if (presenting()) {
    const next = TABS[(TABS.indexOf(tab) + 1) % TABS.length];
    timer = setTimeout(() => { if (location.hash.startsWith("#/sim")) ctx.go(`#/sim/${next[0]}`); }, tab[3] * 1000);
  }
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && presenting()) { setPresent(false); clearTimeout(timer); }
});
document.addEventListener("fullscreenchange", () => {
  if (!document.fullscreenElement && presenting()) { setPresent(false); clearTimeout(timer); }
});
