import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, kpi, table } from "../core/ui.js";
import { nameOf } from "./summary.js";
import { active, candidates, experiments, groups, mlPanel, production, projection, statusPill } from "./engine_parts.js";

const OUTCOME = { "Belanja karena penawaran": ["Inkremental", "pos"], "Memang akan belanja, memakai voucher": ["Non-inkremental", "warn"],
  "Dilihat, tidak dipakai": ["Dilihat", "idle"], "Tidak dilihat": ["Tidak dilihat", "idle"], "Tidak terkirim": ["Tidak terkirim", "idle"] };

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
  return out.slice(0, 40);
}

function outcomePill(o) {
  const [l, t] = OUTCOME[o] || [o, "idle"];
  return `<span class="pill ${t}">${esc(l)}</span>`;
}

function memberTable(rows) {
  if (!rows.length) return card("Member", `<div class="small muted">Belum ada</div>`);
  return card("Member", table(rows, [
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
  const ev = w.events.filter((e) => e.program === code).slice(-12).reverse();
  if (!ev.length) return "";
  return card("Log aktivitas", `<div class="evlist">${ev.map((e) => `<div class="ev ${esc(e.tone || "")}"><span class="small muted">${esc(fmtDate(e.date))}</span><span class="code">${esc(code)}</span><span class="t">${esc(e.text)}</span></div>`).join("")}</div>`);
}

export async function render(root, ctx) {
  const w = ctx.world;
  const code = String(ctx.sub).toUpperCase();
  const d = (w.engines || {})[code];
  ctx.setCrumbs(["Decision Intelligence", "Dunia Simulasi", "Mesin", code]);
  if (!d) {
    root.innerHTML = `<div class="err">Data ${esc(code)} tidak tersedia untuk skenario ini.</div>`;
    return;
  }
  const m = ((w.timeline[w.timeline.length - 1] || {}).programs || {})[code] || {};
  const data = await ctx.store.members();
  const decided = (d.experiments || []).filter((e) => e.decision).length;
  const live = (d.production || []).filter((p) => p.role === "juara").length;
  root.innerHTML = `<div class="small" style="margin-bottom:10px"><a href="#/sim/mesin">← Mesin</a></div>
    <div class="engine-head"><div class="tile">${esc(code)}</div><div><h1>${esc(nameOf(w, code))}</h1>
      <p>${statusPill(w.status[code])} <span class="small muted">${num(decided)} uji selesai · ${num(live)} kebijakan produksi</span></p></div></div>
    <div class="sim-kpis">
      ${kpi("Penawaran", num(m.vouchers || 0), `${num(m.members || 0)} member`)}
      ${kpi("Ditukar", num(m.redeemed || 0), m.vouchers ? pct((m.redeemed || 0) / m.vouchers) : "")}
      ${kpi("Biaya", esc(rpShort(m.cost_rp || 0)))}
      ${kpi("Margin bersih", esc(rpShort(m.true_net_rp || 0)), "", "", true)}
      ${kpi("Opt-out", num(m.opted_out || 0))}
    </div>
    <div class="row cols-2 mt">${projection(latestEval(d, "projection"))}${active(d.active)}</div>
    <div class="mt">${mlPanel(d)}</div>
    <div class="mt">${groups("Per sumber", latestEval(d, "source_results"))}</div>
    <div class="mt">${groups("Per segmen", latestEval(d, "segment_results"))}</div>
    ${(d.production || []).length ? `<div class="mt">${production(d.production)}</div>` : ""}
    <div class="mt">${candidates(d.candidates)}</div>
    <div class="mt">${experiments(d.experiments || [])}</div>
    <div class="mt">${memberTable(memberRows(data.members || [], code))}</div>
    <div class="mt">${events(w, code)}</div>`;
}
