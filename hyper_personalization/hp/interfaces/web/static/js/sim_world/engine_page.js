import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, kpi, table } from "../core/ui.js";
import { nameOf } from "./summary.js";
import { active, candidates, experiments, groups, mlPanel, production, projection, statusPill } from "./engine_parts.js";

const OUT_TONE = { "Belanja karena penawaran": "pos", "Memang akan belanja, memakai voucher": "warn", "Tidak dilihat": "idle",
  "Dilihat, tidak dipakai": "idle", "Tidak terkirim": "idle" };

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

function memberTable(rows) {
  if (!rows.length) return card("Contoh member", `<div class="small muted">Belum ada member contoh untuk mesin ini.</div>`);
  return card("Contoh member", table(rows, [
    { label: "Member", render: (r) => `<b class="small">${esc(r.member)}</b>` },
    { label: "Penawaran", render: (r) => `<span class="small">${r.sku ? `<b>${esc(r.sku)}</b> · ` : ""}${esc(String(r.category).replace(/_/g, " "))}</span><div class="small muted">${r.discount_pct ? `diskon ${num(r.discount_pct)}%` : "tanpa diskon"} · ${esc(String(r.channel).replace(/_/g, " "))}</div>` },
    { label: "Berlaku", render: (r) => `<span class="small">${esc(fmtDate(r.valid_from))} s.d. ${esc(fmtDate(r.valid_to))}</span>` },
    { label: "Hasil", render: (r) => `<span class="pill ${OUT_TONE[r.outcome] || "idle"}">${esc(r.outcome)}</span>${r.opted_out ? ` <span class="pill neg">berhenti</span>` : ""}` },
    { label: "Nilai bersih", num: true, render: (r) => `<b style="color:var(${r.net_rp >= 0 ? "--pos" : "--neg"})">${esc(rpShort(r.net_rp))}</b>` },
  ]), { help: "Kode member adalah samaran; data pribadi tidak ditampilkan. Nilai bersih adalah kebenaran simulasi untuk penawaran itu." });
}

function events(w, code) {
  const ev = w.events.filter((e) => e.program === code).slice(-12).reverse();
  if (!ev.length) return "";
  return card("Aktivitas mesin", `<div class="evlist">${ev.map((e) => `<div class="ev ${esc(e.tone || "")}"><span class="small muted">${esc(fmtDate(e.date))}</span><span class="code">${esc(code)}</span><span class="t">${esc(e.text)}</span></div>`).join("")}</div>`);
}

export async function render(root, ctx) {
  const w = ctx.world;
  const code = String(ctx.sub).toUpperCase();
  const d = (w.engines || {})[code];
  ctx.setCrumbs(["Decision Intelligence", "Dunia Simulasi", "Mesin", code]);
  if (!d) {
    root.innerHTML = `<div class="err">Mesin ${esc(code)} belum ada di dunia simulasi ini. Jalankan ulang simulasi dengan versi terbaru.</div>`;
    return;
  }
  const m = ((w.timeline[w.timeline.length - 1] || {}).programs || {})[code] || {};
  const data = await ctx.store.members();
  const decided = (d.experiments || []).filter((e) => e.decision).length;
  root.innerHTML = `<div class="small" style="margin-bottom:10px"><a href="#/sim/mesin">← Semua mesin</a></div>
    <div class="engine-head"><div class="tile">${esc(code)}</div><div><h1>${esc(nameOf(w, code))}</h1>
      <p>${statusPill(w.status[code])} <span class="small muted">${num(decided)} uji selesai · ${num((d.production || []).filter((p) => p.role === "juara").length)} kebijakan di produksi</span></p></div></div>
    <div class="sim-kpis">
      ${kpi("Penawaran", num(m.vouchers || 0), `${num(m.members || 0)} member`)}
      ${kpi("Dipakai", num(m.redeemed || 0), m.vouchers ? pct((m.redeemed || 0) / m.vouchers) + " dari penawaran" : "")}
      ${kpi("Biaya promosi", esc(rpShort(m.cost_rp || 0)), "Diskon, poin, kanal")}
      ${kpi("Kontribusi bersih", esc(rpShort(m.true_net_rp || 0)), "Kebenaran simulasi", "", true)}
      ${kpi("Berhenti menerima", num(m.opted_out || 0), "Member yang opt-out")}
    </div>
    <div class="row cols-2 mt">${projection(latestEval(d, "projection"))}${active(d.active)}</div>
    <div class="mt">${mlPanel(d)}</div>
    <div class="mt">${groups("Hasil per sumber", latestEval(d, "source_results"), "Pelengkap dari belanja rutin dibandingkan penemuan dari pembeli serupa.")}</div>
    <div class="mt">${groups("Hasil per kelompok", latestEval(d, "segment_results"), "Kelompok yang terbukti merugi (batas atas di bawah nol) tidak ikut saat diteruskan ke produksi.")}</div>
    ${(d.production || []).length ? `<div class="mt">${production(d.production)}</div>` : ""}
    <div class="mt">${candidates(d.candidates)}</div>
    <div class="mt">${experiments(d.experiments || [])}</div>
    <div class="mt">${memberTable(memberRows(data.members || [], code))}</div>
    <div class="mt">${events(w, code)}</div>`;
}
