import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, table } from "../core/ui.js";
import { nameOf } from "./summary.js";
import { PHASES, decisionPill, statusPill } from "./engine_parts.js";

function lastDecision(d) {
  const done = (d?.experiments || []).filter((e) => e.decision);
  return done.length ? done[done.length - 1] : null;
}

function model(d) {
  const a = d?.active?.ml;
  const champ = (d?.production || []).find((p) => p.role === "juara");
  if (!a && !champ) return "—";
  if (a && a.challenger_of) return `${PHASES[a.phase] || "Aturan"} · penantang`;
  if (a) return PHASES[a.phase] || "Aturan";
  return `${champ.ml_phase ? PHASES[champ.ml_phase] : "Aturan"} · juara`;
}

function rows(w) {
  const last = (w.timeline[w.timeline.length - 1] || {}).programs || {};
  return w.programs.map((p) => {
    const d = (w.engines || {})[p.code];
    const m = last[p.code] || {};
    const a = d?.active;
    return { code: p.code, name: nameOf(w, p.code), status: w.status[p.code], dec: lastDecision(d),
      testing: a ? `${String(a.category || "").replace(/_/g, " ")}${a.discount_pct ? ` · ${num(a.discount_pct)}%` : ""}` : "—",
      model: model(d), vouchers: m.vouchers || 0, redeemed: m.redeemed || 0, net: m.true_net_rp || 0 };
  });
}

export async function render(root, ctx) {
  const w = ctx.world;
  if (ctx.sub) {
    const mod = await import("./engine_page.js");
    await mod.render(root, ctx);
    return;
  }
  const list = rows(w);
  const cols = [
    { label: "Mesin", render: (r) => `<b>${esc(r.code)}</b> · ${esc(r.name)}` },
    { label: "Status", render: (r) => statusPill(r.status) },
    { label: "Uji aktif", render: (r) => `<span class="small">${esc(r.testing)}</span>` },
    { label: "Model", render: (r) => `<span class="small">${esc(r.model)}</span>` },
    { label: "Keputusan terakhir", render: (r) => r.dec ? `${decisionPill(r.dec.decision)} <span class="small muted">${esc(fmtDate(r.dec.decided_at))}</span>` : `<span class="small muted">—</span>` },
    { label: "Penawaran", num: true, render: (r) => num(r.vouchers) },
    { label: "Ditukar", num: true, render: (r) => `${num(r.redeemed)} <span class="small muted">${r.vouchers ? pct(r.redeemed / r.vouchers) : ""}</span>` },
    { label: "Margin bersih", num: true, render: (r) => `<b style="color:var(${r.net >= 0 ? "--pos" : "--neg"})">${esc(rpShort(r.net))}</b>` },
  ];
  root.innerHTML = `<h2 class="page-title">Mesin</h2>
    ${card(`${list.length} mesin · margin bersih ${rpShort(list.reduce((s, r) => s + r.net, 0))}`, table(list, cols, { click: true }))}`;
  root.querySelectorAll("tr.click").forEach((tr) => {
    tr.onclick = () => ctx.go(`#/sim/mesin/${list[Number(tr.dataset.i)].code}`);
  });
}
