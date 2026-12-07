import { esc, fmtDate, num, rpShort } from "../core/dom.js";
import { card } from "../core/ui.js";
import { nameOf } from "./summary.js";

const ARMS = { message_only: "pesan", voucher: "voucher" };
const OUTCOME = { "Belanja karena penawaran": ["Inkremental", "pos"], "Memang akan belanja, memakai voucher": ["Non-inkremental", "warn"],
  "Dilihat, tidak dipakai": ["Dilihat", "idle"], "Tidak dilihat": ["Tidak dilihat", "idle"], "Tidak terkirim": ["Tidak terkirim", "idle"] };
const STORY = { "Belanja karena penawaran": "Inkremental", "Memang akan belanja, memakai voucher": "Non-inkremental",
  "Berhenti menerima penawaran": "Opt-out", "Melihat, tidak memakai": "Dilihat", "Menerima dari beberapa mesin": "Multi-mesin" };

const pillOf = (map, k) => { const [l, t] = map[k] || [k, "idle"]; return `<span class="pill ${t}">${esc(l)}</span>`; };

function offer(w, o) {
  const what = o.benefit === "points" ? `Poin ${num(o.discount_pct)}%` : o.discount_pct ? `Diskon ${num(o.discount_pct)}%` : "Pengingat";
  const arm = o.arm && ARMS[o.arm] ? ` · ${ARMS[o.arm]}` : "";
  const item = o.sku ? `${o.sku} · ${String(o.category).replace(/_/g, " ")}` : String(o.category).replace(/_/g, " ");
  return `<b>${esc(o.program)} · ${esc(nameOf(w, o.program))}</b><div class="small">${esc(what)}${esc(arm)} · ${esc(item)}</div>`;
}

function step(w, o) {
  const meta = [
    o.viewed_at ? `Dilihat ${fmtDate(o.viewed_at.slice(0, 10))} ${o.viewed_at.slice(11)}` : "Tidak dilihat",
    o.purchase_at ? `Belanja ${fmtDate(o.purchase_at.slice(0, 10))}` : "",
    o.contacts_window ? `${num(o.contacts_window)} kontak/28 hari` : "",
  ].filter(Boolean).join(" · ");
  return `<div class="step"><div class="small muted">${esc(fmtDate(o.valid_from))} – ${esc(fmtDate(o.valid_to))}<br>${esc(String(o.channel).replace(/_/g, " "))}</div>
    <div>${offer(w, o)}<div class="small muted" style="margin-top:6px">${esc(meta)}</div>
      <div style="margin-top:6px">${pillOf(OUTCOME, o.outcome)}${o.opted_out ? ` <span class="pill neg">Opt-out</span>` : ""}</div></div>
    <div class="r"><div class="small muted">Margin bersih</div><b>${esc(rpShort(o.net_rp))}</b>${o.discount_rp ? `<div class="small muted">Biaya ${esc(rpShort(o.discount_rp))}</div>` : ""}</div></div>`;
}

function detail(w, m) {
  const tag = m.priority === null ? "" : m.priority ? `<span class="pill info">Prioritas · skor ${num(m.score, 2)}</span>` : `<span class="pill idle">Non-prioritas</span>`;
  return card(`${m.member}`, `<div style="display:flex;gap:8px;align-items:center;margin-bottom:12px">${tag}
      <span class="small muted">Margin bersih</span><b>${esc(rpShort(m.net_rp))}</b></div>
    <div class="journey">${m.offers.map((o) => step(w, o)).join("")}</div>`);
}

export async function render(root, ctx) {
  const w = ctx.world;
  const data = await ctx.store.members();
  const list = data.members || [];
  if (!list.length) { root.innerHTML = `<div class="empty">Belum ada data</div>`; return; }
  let sel = 0;
  root.innerHTML = `<h2 class="page-title">Member</h2>
    <div class="row" style="grid-template-columns:280px minmax(0,1fr)"><div class="card"><div class="mlist" id="ml"></div></div><div id="md"></div></div>`;
  const draw = () => {
    root.querySelector("#ml").innerHTML = list.map((m, i) => `<button class="${i === sel ? "on" : ""}" data-i="${i}"><b>${esc(m.member)}</b><small>${esc(STORY[m.story] || m.story)} · ${esc(rpShort(m.net_rp))}</small></button>`).join("");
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
