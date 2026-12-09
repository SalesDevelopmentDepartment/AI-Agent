import { api, esc } from "./core/dom.js";
import { homeTop } from "./home_top.js";
import { coverage, filters, layerMap, roadmap } from "./home_parts.js";
import { activityCard } from "./team.js";
import { bindDocs, docButton } from "./core/modal.js";

const filter = { phase: null, status: null };

export async function renderHome(root, ctx) {
  ctx.setCrumbs(["Member Hub", "Beranda"]);
  ctx.setEnv(`<span class="pill info">Shadow</span>`);
  const draw = (p) => {
    const live = p.engines.filter((e) => e.live && !(p.retired || ["discovery", "replenishment"]).includes(e.id));
    const prm = live.find((e) => e.id === "promotion")?.runtime;
    const now = p.phases.find((ph) => ph.state === "now");
    root.innerHTML = `<div class="hm">
      ${homeTop(p)}
      <section class="hm-sec"><div class="hm-sh"><h2>Progres program</h2></div>
        <div class="hm-pair">${coverage(p)}${activityCard(p)}</div></section>
      ${p.catalog_error ? `<div class="err mt2">Katalog gagal dimuat ulang: ${esc(p.catalog_error)}</div>` : ""}
      <section class="hm-sec"><div class="hm-sh"><h2>Roadmap</h2>
        <span class="hm-note">Tahap ${now ? now.no : "—"} · ${now ? esc(now.name) : ""}</span></div>${roadmap(p, filter)}</section>
      <section class="hm-sec"><div class="hm-sh map-h"><h2>Peta modul ${docButton("program", "Program Hyper-Personalization PEPITO", "Dokumentasi")}</h2>${filters(p, filter)}</div>
        <div class="layers">${layerMap(p, filter)}</div></section></div>`;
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
