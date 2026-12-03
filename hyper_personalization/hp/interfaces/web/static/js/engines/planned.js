import { api, esc } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { card, pill } from "../core/ui.js";
import { flowDiagram } from "../core/charts.js";
import { progressCard } from "../team.js";
import { bindDocs, docButton } from "../core/modal.js";
import { biaBacktest, contact, events, opsRuns, fairness, fairnessBenefit, freshness, funnel, guardrail, guardStatus, portfolio, production, registry } from "./promotion/assurance_parts.js";

const LIVE = {
  guardrail: (d) => guardrail(d.active) + d.production.map((p) => `<div class="as-sub"><span class="small muted">Produksi ${esc(p.category)}</span>${guardStatus(p.guardrail, "rollout")}</div>`).join(""),
  exposure: (d) => funnel(d.active),
  fairness: (d) => fairness(d.active?.fairness, d.active?.fairness_table) + `<div class="as-sub"><span class="small muted">Dampak per kelompok</span>${fairnessBenefit(d.fairness_benefit)}</div>`,
  holdout: (d) => portfolio(d.portfolio) + production(d.production),
  economics: (d) => portfolio(d.portfolio),
  bia: { url: "/api/engines/promotion/bia_backtest", render: biaBacktest, link: false },
  contact: (d) => contact(d.contact) + events(d.events.filter((e) => e.event === "CONTACT_CAP_BREACH")),
  mlops: (d) => registry(d.registry) + production(d.production),
  operations: (d) => `<div class="small">${freshness(d.data) || "Status data belum tercatat."}</div>`
    + `<div class="as-sub"><span class="small muted">Run harian terakhir</span>${opsRuns(d.ops)}</div>`
    + events(d.events.filter((e) => e.event.startsWith("DATA_"))),
};

async function liveCard(root, id) {
  const slot = root.querySelector("#live");
  if (!slot) return;
  try {
    const live = typeof LIVE[id] === "function" ? { url: "/api/engines/promotion/assurance", render: LIVE[id], link: true } : LIVE[id];
    const d = await api(live.url);
    const body = live.link ? (d.available ? live.render(d) + `<div class="mt"><a class="btn" href="#/engine/promotion/pemantauan">Buka tab Pemantauan</a></div>`
      : `<p class="muted small">Belum ada state mesin.</p>`) : live.render(d);
    slot.innerHTML = card("Hasil mesin terkini", body, { help: "Dibaca langsung dari state mesin promosi yang sedang berjalan.", sub: "Personalized Promotion" });
  } catch (e) {
    slot.innerHTML = "";
  }
}

const NOTE = {
  built: "Komponen ini sudah dibangun dan dipakai oleh mesin yang aktif. Ia tidak memiliki tampilan operasional sendiri; hasilnya terlihat di halaman mesin yang memakainya.",
  partial: "Sebagian komponen ini sudah dibangun dan dipakai mesin promosi. Bagian yang tersisa dikerjakan pada tahap roadmap-nya.",
  planned: "Modul ini dibangun pada tahapnya di roadmap, setelah kriteria tahap sebelumnya terpenuhi. Kerangka eksperimen, logging, dan guardrail yang sudah teruji dipakai ulang.",
  deferred: "Sesuai kesepakatan, modul ini sengaja ditunda. Ia baru dibangun ketika pemicunya terpenuhi dan terbukti mengalahkan baseline yang lebih sederhana.",
};

const STEP_TONE = { built: "pos", partial: "warn", planned: "idle", deferred: "idle" };

export async function render(root, ctx) {
  const m = ctx.meta;
  const all = ctx.platform.engines;
  const layer = ctx.platform.layers.find((l) => l.id === m.layer);
  const phase = ctx.platform.phases.find((p) => p.no === m.phase_no);
  const byId = Object.fromEntries(all.map((e) => [e.id, e]));
  ctx.setCrumbs(["Decision Intelligence", layer ? layer.name : "Modul", m.name]);
  ctx.setEnv(pill(m.status));
  const list = (items, ic) => `<div class="stack">${items.map((x) => `<div class="li"><span class="ic">${icon(ic)}</span><span>${esc(x)}</span></div>`).join("")}</div>`;
  const links = (ids) => ids.length ? `<div class="mlinks">${ids.map((id) => byId[id]).filter(Boolean).map((e) =>
    `<a href="#/engine/${e.id}" class="mlink st-${e.status}"><span class="code">${esc(e.code)}</span>${esc(e.name)}</a>`).join("")}</div>` : `<p class="muted small" style="margin:0">Tidak ada</p>`;
  const usedBy = all.filter((e) => e.deps.includes(m.id)).map((e) => e.id);
  const progress = [
    m.built.length ? card("Sudah dibangun", list(m.built, "check"), { cls: "st-box built" }) : "",
    m.pending.length ? card("Yang tersisa", list(m.pending, "clock"), { cls: "st-box pending" }) : "",
    (m.blocked || []).length ? card("Menunggu pihak luar", list(m.blocked, "lock"), { cls: "st-box trigger" }) : "",
    m.trigger ? card("Pemicu untuk mulai", `<p style="margin:0">${esc(m.trigger)}</p>`, { cls: "st-box trigger" }) : "",
  ].filter(Boolean);
  root.innerHTML = `
    <div class="engine-head"><div class="tile ${m.status === "planned" || m.status === "deferred" ? "off" : ""}">${esc(m.code)}</div>
      <div><h1>${esc(m.name)}</h1><p>${esc(m.summary)}</p></div>
      <div class="right"><span class="pill plain idle">${esc(m.phase)}</span>${pill(m.status)}${docButton(`module/${m.id}`, `${m.code} · ${m.name}`)}</div></div>
    <div class="hero"><div class="eyebrow">${esc(layer ? layer.name : "")} · pertanyaan bisnis yang dijawab</div><h2>${esc(m.question)}</h2>
      <p>Ukuran keberhasilan: <b>${esc(m.metric)}</b>. Kanal atau pemakai: <b>${esc(m.channel)}</b>.</p></div>
    <div class="card mt2"><div class="card-h"><h3>Alur kerja</h3><span class="sub">${esc(m.phase)}${phase ? " · " + esc(phase.name) : ""}</span></div>
      ${flowDiagram(m.flow.map((f) => ({ name: f.name, desc: esc(f.desc), tone: STEP_TONE[m.status] || "idle" })), { planned: true })}</div>
    <div class="row cols-2 mt">${card("Data yang dibutuhkan", list(m.inputs, "db"))}${card("Keluaran", list(m.outputs, "send"))}</div>
    ${progress.length ? `<div class="row mt prog">${progress.join("")}</div>` : ""}
    ${LIVE[m.id] ? `<div class="mt" id="live"></div>` : ""}
    ${progressCard(m)}
    <div class="row cols-2 mt">
      ${card("Bergantung pada", links(m.deps), { help: "Modul yang harus tersedia lebih dulu agar modul ini dapat bekerja." })}
      ${card("Dipakai oleh", links(usedBy), { help: "Modul lain yang memakai keluaran modul ini." })}</div>
    <div class="row cols-2 mt">
      ${card("Dasar", list(m.source, "brief"), { help: "Bagian dokumen strategi dan kesepakatan diskusi yang menjadi dasar modul ini." })}
      ${card("Status pengembangan", `<p class="muted" style="margin:0">${NOTE[m.status] || ""}</p>${phase ? `<div class="formula mt" style="white-space:normal;font-family:var(--font)"><em>Tahap ${phase.no} selesai jika:</em> ${esc(phase.exit)}</div>` : ""}`)}</div>`;
  bindDocs(root);
  if (LIVE[m.id]) liveCard(root, m.id);
}
