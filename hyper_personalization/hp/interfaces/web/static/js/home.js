import { api, esc, num, title } from "./core/dom.js";
import { kpi } from "./core/ui.js";
import { coverage, filters, layerMap, liveCard, roadmap } from "./home_parts.js";
import { activityCard } from "./team.js";
import { bindDocs, docButton } from "./core/modal.js";

const filter = { phase: null, status: null };

export async function renderHome(root, ctx) {
  ctx.setCrumbs(["Member Hub", "Beranda"]);
  ctx.setEnv(`<span class="pill info">Shadow</span>`);
  const draw = (p) => {
    const live = p.engines.filter((e) => e.live && !(p.retired || ["discovery", "replenishment"]).includes(e.id));
    const prm = live.find((e) => e.id === "promotion")?.runtime;
    const running = p.engines.filter((e) => ["shadow", "built", "partial"].includes(e.status)).length;
    const now = p.phases.find((ph) => ph.state === "now");
    root.innerHTML = `
      <h2 class="page-title">Beranda</h2>
      <div class="row cols-3">
        ${kpi("Modul", `${running} / ${p.engines.length}`, `${live.length} mesin aktif`)}
        ${kpi("Member App", prm?.audience ? num(prm.audience.population) : "—", prm?.audience ? `${num(prm.audience.eligible)} memenuhi syarat` : "")}
        ${kpi("Rekomendasi PRM", prm?.headline ? (prm.headline.status === "GO" ? esc(title(prm.headline.category)) : "Tahan") : "…", prm ? `data ${esc(prm.as_of)}` : "")}
      </div>
      <div class="row home-top mt2"><div class="live-stack">${live.map(liveCard).join("")}</div>${coverage(p)}</div>
      ${p.catalog_error ? `<div class="err mt2">Katalog gagal dimuat ulang: ${esc(p.catalog_error)}</div>` : ""}
      <div class="mt2">${activityCard(p)}</div>
      <div class="card mt2"><div class="card-h"><h3>Roadmap</h3>
        <span class="sub">Tahap ${now ? now.no : "—"} · ${now ? esc(now.name) : ""}</span></div>${roadmap(p, filter)}</div>
      <div class="map-h mt2"><div><h3>Peta modul ${docButton("program", "Program Hyper-Personalization PEPITO", "Dokumentasi")}</h3></div>${filters(p, filter)}</div>
      <div class="layers">${layerMap(p, filter)}</div>`;
    root.querySelectorAll(".ecard, .mtile").forEach((c) => {
      c.addEventListener("click", () => ctx.go(`#/engine/${c.dataset.id}`));
      c.addEventListener("keydown", (ev) => { if (ev.key === "Enter") ctx.go(`#/engine/${c.dataset.id}`); });
    });
    bindDocs(root);
    root.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => {
      const v = b.dataset.val;
      filter[b.dataset.kind] = v === "" ? null : b.dataset.kind === "phase" ? Number(v) : v;
      draw(p);
    }));
    root.querySelectorAll(".roadmap .ph").forEach((el) => el.addEventListener("click", () => {
      const n = Number(el.dataset.phase);
      filter.phase = filter.phase === n ? null : n;
      draw(p);
      root.querySelector(".map-h").scrollIntoView({ behavior: "smooth", block: "start" });
    }));
    return prm;
  };
  let prm = draw(ctx.platform);
  const poll = async () => {
    if (!document.body.contains(root) || (location.hash && location.hash !== "#/")) return;
    const busy = prm && prm.state !== "ready" && prm.state !== "error";
    const p = await api("/api/platform");
    prm = draw(p);
    setTimeout(poll, busy ? 4000 : 60000);
  };
  setTimeout(poll, 4000);
}
