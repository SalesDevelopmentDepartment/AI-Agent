import { bindDocs, docButton } from "../../core/modal.js";
import { api, esc, fmtDate } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { errorBox, loader, pill } from "../../core/ui.js";

const BASE = "/api/engines/promotion/";
const TABS = [
  ["ringkasan", "Ringkasan", () => import("./overview.js")],
  ["bukti", "Bukti simulasi", () => import("./proof.js")],
  ["data", "Data & kualitas", () => import("./data.js")],
  ["audiens", "Audiens", () => import("./audience.js")],
  ["kategori", "Evaluasi kategori", () => import("./categories.js")],
  ["simulasi", "Simulasi governance", () => import("./simulation.js")],
  ["keputusan", "Keputusan & eksekusi", () => import("./decision.js")],
  ["pemantauan", "Pemantauan", () => import("./assurance.js")],
  ["riwayat", "Riwayat", () => import("./history.js")],
];
const cache = {};

export const store = {
  get: (k) => (cache[k] ??= api(BASE + k)),
  post: (k, body) => api(BASE + k, body),
  run: (name) => api(BASE + "run?name=" + encodeURIComponent(name)),
  reset: () => { for (const k of Object.keys(cache)) delete cache[k]; },
};

function waiting(root, st) {
  const steps = [["loading", "Memuat transaksi member dari database"], ["computing", "Menghitung rencana untuk setiap kategori"], ["ready", "Siap"]];
  const idx = steps.findIndex((s) => s[0] === st.state);
  root.innerHTML = `<div class="card" style="max-width:640px;margin:30px auto"><div class="card-h"><h3>Mesin sedang menyiapkan analisis</h3></div>
    <div class="stepper">${steps.slice(0, 2).map((s, i) => `<div class="s ${i < idx ? "pass" : ""}"><div class="k">${i < idx ? "✓" : i + 1}</div>
      <h4>${esc(s[1])}</h4><p class="small">${i === idx ? '<span class="spin" style="display:inline-block;vertical-align:-4px;margin-right:8px"></span>sedang berjalan' : i < idx ? "selesai" : "menunggu"}</p></div>`).join("")}</div>
    <p class="small muted" style="margin:0">Dilakukan sekali saat platform dinyalakan (±2–3 menit). Setelah itu setiap halaman dan simulasi terbuka dalam hitungan detik.</p></div>`;
}

export async function render(root, ctx) {
  const tab = TABS.find((t) => t[0] === ctx.tab) || TABS[0];
  const meta = ctx.meta;
  ctx.setCrumbs(["Decision Intelligence", meta.name, tab[1]]);
  let st;
  try { st = await api(BASE + "status"); } catch (e) { root.innerHTML = errorBox(e); return; }
  const consent = st.assume_app_consent ? `<span class="pill warn" title="Menunggu konfirmasi legal">Consent diasumsikan dari aktivasi app</span>` : "";
  ctx.setEnv(`${pill("shadow", "Shadow · tidak dieksekusi")}${consent}<span class="pill plain idle">Data ${esc(fmtDate(st.as_of))}</span>`);
  root.innerHTML = `
    <div class="engine-head"><div class="tile">${esc(meta.code)}</div>
      <div><h1>${esc(meta.name)}</h1><p>${esc(meta.question)}</p></div>
      <div class="right">${docButton(`module/${meta.id}`, `${meta.code} · ${meta.name}`)}<button class="btn primary" id="story" ${st.state !== "ready" ? "disabled" : ""}>${icon("play")}Mode presentasi</button></div></div>
    <div class="tabs">${TABS.map((t) => `<a href="#/engine/${meta.id}/${t[0]}" class="${t === tab ? "active" : ""}">${esc(t[1])}</a>`).join("")}</div>
    <div id="page"></div>`;
  bindDocs(root);
  const page = root.querySelector("#page");
  if (st.state === "error") { page.innerHTML = errorBox(st.message); return; }
  if (st.state !== "ready") {
    waiting(page, st);
    setTimeout(() => { if (location.hash.startsWith(`#/engine/${meta.id}`)) render(root, ctx); }, 3000);
    return;
  }
  root.querySelector("#story").onclick = async () => (await import("./story.js")).open(store, meta);
  if (ctx.tab === "presentasi") (await import("./story.js")).open(store, meta);
  page.innerHTML = loader("Menyusun tampilan");
  try {
    const mod = await tab[2]();
    await mod.render(page, { ...ctx, store, base: `#/engine/${meta.id}/` });
  } catch (e) {
    page.innerHTML = errorBox(e);
  }
}
