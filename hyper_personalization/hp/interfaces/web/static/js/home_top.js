import { esc, num, title } from "./core/dom.js";
import { icon } from "./core/icons.js";
import { engines, slug } from "./sidebar.js";

const VERDICT = { GO: ["Layak diluncurkan", "go"], NO_GO: ["Ditahan", "hold"], POSTPONE: ["Ditunda", "hold"] };

function door(href, ic, name, text, art) {
  return `<a class="hm-door" href="${href}"><span class="hm-di">${icon(ic)}</span><b>${esc(name)}</b><small>${esc(text)}</small><span class="hm-art">${art}</span>
    <span class="hm-go">${icon("arrow")}</span></a>`;
}

const ART = {
  member: `<i style="flex:59" class="a"></i><i style="flex:31" class="b"></i><i style="flex:10" class="c"></i>`,
  orch: Array.from({ length: 21 }, (_, i) => `<i class="${[3, 9, 10, 16, 17, 18].includes(i) ? "x" : i === 20 ? "w" : "o"}"></i>`).join(""),
  flow: `<i></i><em></em><i></i><em></em><i class="on"></i><em></em><i></i>`,
};

function engineCard(e) {
  const rt = e.runtime;
  const au = rt?.audience;
  const h = rt?.headline;
  const [label, tone] = h ? VERDICT[h.status] || [h.status, "hold"] : [e.live ? "Shadow" : "Belum aktif", "idle"];
  const w = (v) => (au?.population ? Math.max(3, (100 * v) / au.population) : 0);
  return `<article class="hm-eng">
    <header><span class="hm-code">${esc(e.code)}</span><div><b>${esc(e.name)}</b><small>${esc(e.channel || "")}</small></div><span class="hm-v ${tone}">${esc(label)}</span></header>
    ${au ? `<div class="hm-fun"><div><span>Layak</span><b>${num(au.eligible)}</b></div><div><span>Target uji</span><b>${num(au.target)}</b></div><div><span>Dari</span><b>${num(au.population)}</b></div></div>
      <div class="hm-bars" aria-hidden="true"><i style="width:100%"></i><i style="width:${w(au.eligible)}%"></i><i style="width:${w(au.target)}%"></i></div>` : `<p class="hm-none">${e.live ? "Menunggu run berikutnya" : "Belum menjalankan data nyata"}</p>`}
    ${h ? `<p class="hm-why">${h.status === "GO" ? `Kandidat terbaik: <b>${esc(h.title || title(h.category))}</b>` : `${h.passed} dari ${h.candidates} ${esc(h.unit || "kandidat")} lolos uji kelayakan`}</p>` : ""}
    <footer><a href="#/mesin/${slug(e)}/cara">${icon("play")}Cara kerja</a><a href="#/mesin/${slug(e)}/ringkasan">Ringkasan ${icon("chevron")}</a></footer>
  </article>`;
}

export function homeTop(p) {
  const prm = p.engines.find((e) => e.id === "promotion")?.runtime;
  const running = p.engines.filter((e) => ["shadow", "built", "partial"].includes(e.status)).length;
  const list = engines(p);
  const date = new Date().toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  return `<header class="hm-head"><div><h1>Beranda</h1><p>${esc(date)} <span>·</span> ${running} dari ${p.engines.length} modul berjalan
      ${prm?.as_of ? `<span>·</span> data ${esc(prm.as_of)}` : ""}${prm?.audience ? `<span>·</span> ${num(prm.audience.population)} member app` : ""}</p></div></header>
    <div class="hm-doors">
      ${door("#/hub", "users", "Personalisasi Member", "Siapa diberi apa minggu ini, kenapa, dan hasilnya.", `<span class="hm-split">${ART.member}</span>`)}
      ${door("#/orkestrasi", "layers", "Orkestrasi Keputusan", "Lab interaktif: ikuti satu keputusan melewati setiap gerbang.", `<span class="hm-grid">${ART.orch}</span>`)}
      ${door(list[0] ? `#/mesin/${slug(list[0])}/cara` : "#/mesin", "play", "Cara kerja mesin", "Alur animasi dari data masuk sampai keputusan keluar.", `<span class="hm-flow">${ART.flow}</span>`)}
    </div>
    <section class="hm-sec"><div class="hm-sh"><h2>Mesin aksi</h2><a href="#/mesin">Semua mesin ${icon("chevron")}</a></div>
      <div class="hm-engs">${list.map(engineCard).join("")}</div></section>`;
}
