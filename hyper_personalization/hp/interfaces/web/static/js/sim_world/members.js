import { esc, fmtDate, num, rpShort } from "../core/dom.js";
import { card, pageHead } from "../core/ui.js";
import { nameOf } from "./summary.js";

const ARMS = { message_only: "pesan tanpa voucher", voucher: "voucher diskon" };

function offerText(w, o) {
  const what = o.benefit === "points" ? `poin setara ${num(o.discount_pct)}%` : o.discount_pct ? `diskon ${num(o.discount_pct)}%` : "pengingat tanpa diskon";
  const arm = o.arm && ARMS[o.arm] ? ` (${ARMS[o.arm]})` : "";
  return `<b>${esc(o.program)} · ${esc(nameOf(w, o.program))}</b><br>${esc(what)}${esc(arm)} untuk ${esc(String(o.category).replace(/_/g, " "))}, berlaku ${esc(fmtDate(o.valid_from))} s.d. ${esc(fmtDate(o.valid_to))}`;
}

function steps(w, o) {
  const pressure = o.contacts_window ? ` · ${num(o.contacts_window)} penawaran lain dalam 28 hari terakhir` : "";
  const seen = o.viewed_at ? `Dilihat ${esc(fmtDate(o.viewed_at.slice(0, 10)))} pukul ${esc(o.viewed_at.slice(11))}` : "Tidak dilihat";
  const buy = o.purchase_at ? ` · belanja ${esc(fmtDate(o.purchase_at.slice(0, 10)))}` : "";
  const opt = o.opted_out ? ` · <span style="color:var(--neg)">berhenti menerima penawaran</span>` : "";
  return `<div class="step"><div class="small muted">${esc(fmtDate(o.valid_from))}<br>${esc(String(o.channel).replace(/_/g, " "))}</div>
    <div>${offerText(w, o)}<div class="small muted" style="margin-top:6px">${seen}${buy}${pressure}${opt}</div>
      <div class="small" style="margin-top:4px">${esc(o.outcome)}</div></div>
    <div class="r"><div class="small muted">Nilai bersih</div><b>${esc(rpShort(o.net_rp))}</b>${o.discount_rp ? `<div class="small muted">biaya ${esc(rpShort(o.discount_rp))}</div>` : ""}</div></div>`;
}

function detail(w, m) {
  const why = m.priority === null ? "" : m.priority
    ? `Mesin menilai member ini <b>prioritas</b> (skor ${num(m.score, 2)}) karena peluang responsnya tinggi.`
    : `Member ini <b>bukan prioritas</b> utama mesin; ia ikut sebagai pembanding agar efek penargetan dapat diukur.`;
  return card(`${m.member} · ${m.story}`, `<p class="small" style="margin-top:0">${why} Total nilai bersih dari member ini: <b>${esc(rpShort(m.net_rp))}</b>.</p>
    <div class="journey">${m.offers.map((o) => steps(w, o)).join("")}</div>`, { help: "Kode member adalah samaran. Data pribadi tidak ditampilkan." });
}

export async function render(root, ctx) {
  const w = ctx.world;
  const data = await ctx.store.members();
  const list = data.members || [];
  if (!list.length) { root.innerHTML = `<div class="empty">Belum ada member yang menerima penawaran.</div>`; return; }
  let sel = 0;
  root.innerHTML = `${pageHead("Apa yang dialami seorang member?", "Contoh perjalanan member")}
    <div class="row" style="grid-template-columns:280px minmax(0,1fr)"><div class="card"><div class="mlist" id="ml"></div></div><div id="md"></div></div>`;
  const draw = () => {
    root.querySelector("#ml").innerHTML = list.map((m, i) => `<button class="${i === sel ? "on" : ""}" data-i="${i}"><b>${esc(m.member)}</b><small>${esc(m.story)} · ${esc(rpShort(m.net_rp))}</small></button>`).join("");
    root.querySelector("#md").innerHTML = detail(w, list[sel]);
    root.querySelectorAll("#ml button").forEach((b) => { b.onclick = () => { sel = Number(b.dataset.i); draw(); }; });
  };
  draw();
  if (ctx.presenting) {
    const t = setInterval(() => {
      if (!document.body.contains(root.querySelector("#ml"))) { clearInterval(t); return; }
      sel = (sel + 1) % list.length;
      draw();
    }, 6000);
  }
}
