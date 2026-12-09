import { bindDocs, docButton } from "../core/modal.js";
import { esc } from "../core/dom.js";
import { card, errorBox, loader, table } from "../core/ui.js";
import { REAL } from "../core/source.js";
import { engines, slug, submenu } from "../sidebar.js";
import { statusPill } from "../sim_world/engine_parts.js";
import { ALIAS, render as renderShadow, supports } from "../engines/shadow.js";

function realOverview(root, ctx) {
  const list = engines(ctx.platform);
  root.innerHTML = `<h2 class="page-title">Mesin</h2>${card(`${list.length} mesin`, table(list, [
    { label: "Mesin", render: (e) => `<b>${esc(e.code)}</b> · ${esc(e.name)}` },
    { label: "Data nyata", render: (e) => `<span class="pill ${e.live ? "info" : "idle"}">${e.live ? "Shadow" : "Belum aktif"}</span>` },
  ], { click: true }))}`;
  root.querySelectorAll("tr.click").forEach((tr) => { tr.onclick = () => ctx.go(`#/mesin/${slug(list[Number(tr.dataset.i)])}/ringkasan`); });
}

async function overview(root, ctx) {
  ctx.setCrumbs(["Member Hub", "Mesin"]);
  if (ctx.source === REAL || !ctx.sim.available) { realOverview(root, ctx); return; }
  const mod = await import("../sim_world/engines.js");
  await mod.render(root, { ...ctx, world: ctx.sim.world, store: ctx.sim.store });
}

export async function render(root, ctx) {
  const [, code, raw] = ctx.parts;
  if (!code) { await overview(root, ctx); return; }
  const meta = engines(ctx.platform).find((e) => slug(e) === code);
  if (!meta) { root.innerHTML = errorBox("Mesin tidak dikenal"); return; }
  const pages = submenu(meta);
  const page = pages.some((p) => p[0] === (ALIAS[raw] || raw)) ? (ALIAS[raw] || raw) : "ringkasan";
  const label = pages.find((p) => p[0] === page)[1];
  ctx.setCrumbs(["Member Hub", "Mesin", meta.code, label]);
  const sim = ctx.source !== REAL && ctx.sim.available ? ctx.sim : null;
  const status = sim ? statusPill(sim.world.status[meta.code]) : `<span class="pill ${meta.live ? "info" : "idle"}">${meta.live ? "Shadow" : "Belum aktif"}</span>`;
  root.innerHTML = `<div class="engine-head"><div class="tile">${esc(meta.code)}</div>
      <div><h1>${esc(meta.name)}</h1><p>${status} <span class="small muted">${esc(label)}</span></p></div>
      <div class="right">${docButton(`module/${meta.id}`, `${meta.code} · ${meta.name}`)}</div></div>
    <div id="page"></div>`;
  bindDocs(root);
  const box = root.querySelector("#page");
  box.innerHTML = loader("Memuat");
  try {
    if (page === "cara") {
      const mod = await import("../flow/page.js");
      mod.renderHow(box, meta, ctx.platform.engines);
    } else if (sim) {
      const mod = await import("../sim_world/engine_page.js");
      await mod.render(box, { ...ctx, meta, page, world: sim.world, store: sim.store });
    } else if (supports(meta, page)) {
      await renderShadow(box, ctx, meta, page, `#/mesin/${slug(meta)}/`);
    } else {
      box.innerHTML = `<div class="card"><div class="small muted" style="margin-bottom:12px">${meta.live ? "Tersedia di mode Simulasi" : "Data nyata belum aktif untuk mesin ini"}</div>
        ${ctx.sim.available ? `<button class="btn" data-source="simulasi">Beralih ke Simulasi</button>` : ""}</div>`;
      box.querySelectorAll("[data-source]").forEach((b) => { b.onclick = () => ctx.switchSource(b.dataset.source); });
    }
  } catch (e) {
    box.innerHTML = errorBox(e);
  }
}

export async function renderPlatform(root, ctx, label) {
  const meta = ctx.platform.engines.find((e) => e.id === "promotion");
  const key = ctx.parts[1];
  ctx.setCrumbs(["Member Hub", "Platform", label]);
  root.innerHTML = `<h2 class="page-title">${esc(label)}</h2><div id="page"></div>`;
  const box = root.querySelector("#page");
  if (!meta?.live || !supports(meta, key)) { box.innerHTML = errorBox("Halaman tidak tersedia"); return; }
  await renderShadow(box, ctx, meta, key, "#/platform/");
}
