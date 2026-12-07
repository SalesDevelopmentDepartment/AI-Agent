import { bindDocs, docButton } from "../../core/modal.js";
import { api, esc, fmtDate } from "../../core/dom.js";
import { errorBox, loader, pill } from "../../core/ui.js";

const TABS = [
  ["ringkasan", "Ringkasan", () => import("./overview.js")],
  ["audiens", "Audiens", () => import("./audience.js")],
  ["kandidat", "Evaluasi kandidat", () => import("./candidates.js")],
  ["riwayat", "Riwayat", () => import("../promotion/history.js")],
];
const caches = {};

export function storeFor(id) {
  const base = `/api/engines/${id}/`;
  const cache = (caches[id] ??= {});
  return {
    get: (k) => (cache[k] ??= api(base + k)),
    run: (name) => api(base + "run?name=" + encodeURIComponent(name)),
    reset: () => { for (const k of Object.keys(cache)) delete cache[k]; },
  };
}

function waiting(root, st, meta) {
  root.innerHTML = `<div class="card" style="max-width:640px;margin:30px auto"><div class="card-h"><h3>Mesin ${esc(meta.code)} sedang menyiapkan analisis</h3></div>
    <p class="small muted" style="margin:0"><span class="spin" style="display:inline-block;vertical-align:-4px;margin-right:8px"></span>${esc(st.message)}. Data transaksi dipakai bersama mesin promosi, jadi halaman ini siap tidak lama setelah mesin promosi siap.</p></div>`;
}

export async function render(root, ctx) {
  const tab = TABS.find((t) => t[0] === ctx.tab) || TABS[0];
  const meta = ctx.meta;
  const store = storeFor(meta.id);
  ctx.setCrumbs(["Decision Intelligence", meta.name, tab[1]]);
  let st;
  try { st = await api(`/api/engines/${meta.id}/status`); } catch (e) { root.innerHTML = errorBox(e); return; }
  const consent = st.assume_app_consent ? `<span class="pill warn" title="Menunggu konfirmasi legal">Consent diasumsikan dari aktivasi app</span>` : "";
  ctx.setEnv(`${pill("shadow", "Shadow · tidak dieksekusi")}${consent}<span class="pill plain idle">Data ${esc(fmtDate(st.as_of))}</span>`);
  root.innerHTML = `
    <div class="engine-head"><div class="tile">${esc(meta.code)}</div>
      <div><h1>${esc(meta.name)}</h1><p>${esc(meta.question)}</p></div>
      <div class="right">${docButton(`module/${meta.id}`, `${meta.code} · ${meta.name}`)}</div></div>
    <div class="tabs">${TABS.map((t) => `<a href="#/engine/${meta.id}/${t[0]}" class="${t === tab ? "active" : ""}">${esc(t[1])}</a>`).join("")}</div>
    <div id="page"></div>`;
  bindDocs(root);
  const page = root.querySelector("#page");
  if (st.state === "error") { page.innerHTML = errorBox(st.message); return; }
  if (st.state !== "ready" && tab[0] !== "riwayat") {
    waiting(page, st, meta);
    setTimeout(() => { if (location.hash.startsWith(`#/engine/${meta.id}`)) render(root, ctx); }, 3000);
    return;
  }
  page.innerHTML = loader("Menyusun tampilan");
  try {
    const mod = await tab[2]();
    await mod.render(page, { ...ctx, store, base: `#/engine/${meta.id}/` });
  } catch (e) {
    page.innerHTML = errorBox(e);
  }
}
