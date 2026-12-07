import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, kpi, table } from "../core/ui.js";
import { active, candidates, experiments, groups, mlPanel, production, projection } from "./engine_parts.js";

const OUTCOME = { "Belanja karena penawaran": ["Inkremental", "pos"], "Memang akan belanja, memakai voucher": ["Non-inkremental", "warn"],
  "Dilihat, tidak dipakai": ["Dilihat", "idle"], "Tidak dilihat": ["Tidak dilihat", "idle"], "Tidak terkirim": ["Tidak terkirim", "idle"] };
const empty = (t) => `<div class="card"><div class="small muted">${esc(t)}</div></div>`;

function latestEval(d, key) {
  const a = d.active?.[key];
  if (a) return a;
  const e = [...(d.experiments || [])].reverse().find((x) => x.evaluation && x.evaluation[key]);
  return e ? e.evaluation[key] : null;
}

function memberRows(members, code) {
  const out = [];
  for (const m of members) {
    for (const o of m.offers.filter((x) => x.program === code)) out.push({ member: m.member, ...o });
  }
  return out.slice(0, 60);
}

function outcomePill(o) {
  const [l, t] = OUTCOME[o] || [o, "idle"];
  return `<span class="pill ${t}">${esc(l)}</span>`;
}

function memberTable(rows) {
  if (!rows.length) return empty("Belum ada");
  return card(`${num(rows.length)} penawaran`, table(rows, [
    { label: "ID", render: (r) => `<b class="small">${esc(r.member)}</b>` },
    { label: "SKU", render: (r) => `<span class="small">${esc(r.sku || "—")}</span>` },
    { label: "Kategori", render: (r) => `<span class="small">${esc(String(r.category).replace(/_/g, " "))}</span>` },
    { label: "Diskon", num: true, render: (r) => (r.discount_pct ? num(r.discount_pct) + "%" : "—") },
    { label: "Kanal", render: (r) => `<span class="small">${esc(String(r.channel).replace(/_/g, " "))}</span>` },
    { label: "Berlaku", render: (r) => `<span class="small">${esc(fmtDate(r.valid_from))} – ${esc(fmtDate(r.valid_to))}</span>` },
    { label: "Hasil", render: (r) => `${outcomePill(r.outcome)}${r.opted_out ? ` <span class="pill neg">Opt-out</span>` : ""}` },
    { label: "Margin bersih", num: true, render: (r) => `<b style="color:var(${r.net_rp >= 0 ? "--pos" : "--neg"})">${esc(rpShort(r.net_rp))}</b>` },
  ]));
}

function events(w, code) {
  const ev = w.events.filter((e) => e.program === code).slice(-30).reverse();
  if (!ev.length) return "";
  return card("Log aktivitas", `<div class="evlist">${ev.map((e) => `<div class="ev ${esc(e.tone || "")}"><span class="small muted">${esc(fmtDate(e.date))}</span><span class="code">${esc(code)}</span><span class="t">${esc(e.text)}</span></div>`).join("")}</div>`);
}

function summary(w, d, code) {
  const m = ((w.timeline[w.timeline.length - 1] || {}).programs || {})[code] || {};
  return `<div class="sim-kpis">
      ${kpi("Penawaran", num(m.vouchers || 0), `${num(m.members || 0)} member`)}
      ${kpi("Ditukar", num(m.redeemed || 0), m.vouchers ? pct((m.redeemed || 0) / m.vouchers) : "")}
      ${kpi("Biaya", esc(rpShort(m.cost_rp || 0)))}
      ${kpi("Margin bersih", esc(rpShort(m.true_net_rp || 0)), "", "", true)}
      ${kpi("Opt-out", num(m.opted_out || 0))}
    </div>
    <div class="row cols-2 mt">${projection(latestEval(d, "projection"))}${active(d.active)}</div>
    ${(d.production || []).length ? `<div class="mt">${production(d.production)}</div>` : ""}`;
}

const realOnly = () => `<div class="card"><div class="small muted" style="margin-bottom:12px">Tersedia di mode Data nyata</div>
    <button class="btn" data-source="nyata">Beralih ke Data nyata</button></div>`;

export async function render(root, ctx) {
  const w = ctx.world;
  const code = ctx.meta.code;
  const d = (w.engines || {})[code];
  if (!d) { root.innerHTML = empty(`Data ${code} tidak tersedia untuk skenario ini`); return; }
  const page = ctx.page;
  if (page === "ringkasan") root.innerHTML = summary(w, d, code);
  else if (page === "model") root.innerHTML = mlPanel(d) || empty("Belum ada model");
  else if (page === "kandidat") root.innerHTML = candidates(d.candidates) || empty("Belum ada");
  else if (page === "segmen") {
    const parts = [groups("Per sumber", latestEval(d, "source_results")), groups("Per segmen", latestEval(d, "segment_results"))].filter(Boolean);
    root.innerHTML = parts.length ? parts.map((x, i) => `<div class="${i ? "mt" : ""}">${x}</div>`).join("") : empty("Belum ada");
  } else if (page === "member") root.innerHTML = memberTable(memberRows((await ctx.store.members()).members || [], code));
  else if (page === "riwayat") root.innerHTML = `${experiments(d.experiments || [])}<div class="mt">${events(w, code)}</div>`;
  else root.innerHTML = realOnly();
  root.querySelectorAll("[data-source]").forEach((b) => { b.onclick = () => ctx.switchSource(b.dataset.source); });
}
