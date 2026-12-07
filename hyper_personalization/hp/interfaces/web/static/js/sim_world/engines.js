import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, insight, pageHead, table } from "../core/ui.js";
import { nameOf } from "./summary.js";
import { DECISION, PHASES, decisionPill, statusPill } from "./engine_parts.js";

function lastDecision(d) {
  const done = (d?.experiments || []).filter((e) => e.decision);
  return done.length ? done[done.length - 1] : null;
}

function mlText(d) {
  const a = d?.active?.ml;
  const champ = (d?.production || []).find((p) => p.role === "juara");
  if (!a && !champ) return "—";
  const parts = [];
  if (a) parts.push(`${PHASES[a.phase] || "Aturan"}${a.challenger_of ? " · penantang" : ""}`);
  if (champ) parts.push(`Juara: ${champ.ml_phase ? PHASES[champ.ml_phase] : "aturan"}`);
  return parts.join(" · ");
}

function rows(w) {
  const last = (w.timeline[w.timeline.length - 1] || {}).programs || {};
  return w.programs.map((p) => {
    const d = (w.engines || {})[p.code];
    const m = last[p.code] || {};
    const dec = lastDecision(d);
    const a = d?.active;
    return { code: p.code, name: nameOf(w, p.code), status: w.status[p.code], d, dec,
      testing: a ? `${String(a.category || "").replace(/_/g, " ")}${a.discount_pct ? ` · ${num(a.discount_pct)}%` : ""}` : "—",
      ml: mlText(d), vouchers: m.vouchers || 0, redeemed: m.redeemed || 0, net: m.true_net_rp || 0 };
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
  const total = list.reduce((s, r) => s + r.net, 0);
  const cols = [
    { label: "Mesin", render: (r) => `<b>${esc(r.code)}</b> · ${esc(r.name)}` },
    { label: "Status", render: (r) => statusPill(r.status) },
    { label: "Uji berjalan", render: (r) => `<span class="small">${esc(r.testing)}</span>` },
    { label: "Machine learning", render: (r) => `<span class="small">${esc(r.ml)}</span>` },
    { label: "Keputusan terakhir", render: (r) => r.dec ? `${decisionPill(r.dec.decision)} <span class="small muted">${esc(fmtDate(r.dec.decided_at))}</span>` : `<span class="small muted">Belum ada</span>` },
    { label: "Penawaran", num: true, render: (r) => num(r.vouchers) },
    { label: "Dipakai", num: true, render: (r) => `${num(r.redeemed)} <span class="small muted">${r.vouchers ? pct(r.redeemed / r.vouchers) : ""}</span>` },
    { label: "Kontribusi bersih", num: true, render: (r) => `<b style="color:var(${r.net >= 0 ? "--pos" : "--neg"})">${esc(rpShort(r.net))}</b>` },
  ];
  root.innerHTML = `${pageHead("Apa yang sedang dikerjakan setiap mesin?", "Mesin aksi")}
    ${card(`${list.length} mesin · total kontribusi bersih ${rpShort(total)}`, table(list, cols, { click: true }), { help: "Klik baris untuk membuka halaman mesin: uji berjalan, machine learning, kandidat, riwayat keputusan, hasil per kelompok, dan contoh member." })}
    <div class="mt">${insight("Cara membaca", ["Setiap mesin menjalankan satu uji acak pada satu waktu dengan kelompok kontrol. Kebijakan yang terbukti untung berjalan di produksi sebagai juara; kebijakan berikutnya diuji sebagai penantang.",
      `Keputusan: ${Object.values(DECISION).map((x) => x[0]).join(", ")}.`])}</div>`;
  root.querySelectorAll("tr.click").forEach((tr) => {
    tr.onclick = () => ctx.go(`#/sim/mesin/${list[Number(tr.dataset.i)].code}`);
  });
}
