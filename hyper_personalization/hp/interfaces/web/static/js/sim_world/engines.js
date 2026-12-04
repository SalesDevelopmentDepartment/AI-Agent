import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, insight, pageHead, pill } from "../core/ui.js";
import { nameOf } from "./summary.js";

const IDS = { PRM: "promotion", WBK: "winback", CMP: "complement", DSC: "discovery", BND: "bundle", RPL: "replenishment",
  LOY: "loyalty", SUP: "supplier" };
const STATUS = { IDLE: ["Menunggu kandidat", "idle"], NO_GO: ["Tidak ada yang layak", "warn"], RUNNING_STAGE1: ["Uji tahap 1", "info"],
  RUNNING_STAGE2: ["Uji tahap 2", "info"], PRODUCTION: ["Produksi", "pos"], SUSPENDED: ["Dihentikan sementara", "neg"] };

function status(s) {
  const [label, tone] = STATUS[s] || [s || "Belum berjalan", "idle"];
  return `<span class="pill ${tone}">${esc(label)}</span>`;
}

function tile(w, code, live) {
  const m = (w.timeline[w.timeline.length - 1].programs || {})[code];
  const ev = w.events.filter((e) => e.program === code && e.tone !== "muted").slice(-4).reverse();
  const link = live.has(IDS[code]) ? `<a class="small" href="#/engine/${IDS[code]}">Buka halaman mesin</a>` : "";
  const body = `<div class="small muted" style="margin-bottom:10px">${status(w.status[code])} ${link}</div>
    ${m ? `<div class="row cols-3" style="gap:10px">
      <div><div class="small muted">Penawaran</div><b>${num(m.vouchers)}</b></div>
      <div><div class="small muted">Dipakai</div><b>${num(m.redeemed)}</b> <span class="small muted">${m.vouchers ? pct(m.redeemed / m.vouchers) : ""}</span></div>
      <div><div class="small muted">Kontribusi bersih</div><b>${esc(rpShort(m.true_net_rp))}</b></div></div>` : `<div class="small muted">Belum mengirim penawaran.</div>`}
    <div class="mt" style="margin-top:12px">${ev.length ? ev.map((e) => `<div class="small" style="padding:4px 0;border-top:1px solid var(--line)"><span class="muted">${esc(fmtDate(e.date))}</span> · ${esc(e.text)}</div>`).join("") : `<div class="small muted">Belum ada keputusan.</div>`}</div>`;
  return card(`${code} · ${nameOf(w, code)}`, body);
}

export async function render(root, ctx) {
  const w = ctx.world;
  const live = new Set((ctx.platform.engines || []).filter((e) => e.live).map((e) => e.id));
  const codes = w.programs.map((p) => p.code);
  root.innerHTML = `${pageHead("Bagaimana setiap mesin mengambil keputusan?", "Delapan mesin aksi di satu dunia")}
    ${insight("Cara kerja", ["Setiap mesin mencari kandidat penawaran, memeriksa apakah dampaknya dapat dibuktikan, lalu meluncurkan uji acak dengan kelompok kontrol. Hasil uji menentukan apakah program diperbesar atau dihentikan.",
      "Mesin mengantre: mesin yang lolos uji mengambil member secukupnya agar dampaknya tetap dapat dibuktikan, lalu sisanya tersedia untuk mesin berikutnya. Member yang sedang ikut uji satu mesin tidak disentuh mesin lain, sehingga kelompok kontrol tetap bersih dan member tidak dibanjiri penawaran."])}
    <div class="row cols-2 mt">${codes.map((c) => tile(w, c, live)).join("")}</div>
    <div class="mt">${pill("shadow", "Status di halaman mesin")} <span class="small muted">Halaman mesin menampilkan rencana mesin hari ini di data nyata (shadow), bukan dunia simulasi.</span></div>`;
}
