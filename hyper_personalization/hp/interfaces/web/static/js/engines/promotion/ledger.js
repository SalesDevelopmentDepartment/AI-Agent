import { esc, fmtDate, num, pct, rpShort } from "../../core/dom.js";
import { card, kpi, table } from "../../core/ui.js";

const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : "—");
const rp = (v) => (v == null ? "—" : rpShort(v));

const COLS = [
  { label: "Mesin", render: (r) => `<b>${esc(r.code)}</b>` },
  { label: "Uji selesai", num: true, render: (r) => num(r.done) },
  { label: "Diteruskan", num: true, render: (r) => num(r.scaled) },
  { label: "Proyeksi", num: true, help: "Setahun, batas bawah dari eksperimen yang diteruskan", render: (r) => rp(r.projection) },
  { label: "Produksi", num: true, help: "Terukur vs global holdout", render: (r) => rp(r.production) },
  { label: "Run-rate", num: true, help: "Per tahun", render: (r) => rp(r.run_rate) },
  { label: "Finance", num: true, help: "Tervalidasi Finance", render: (r) => rp(r.finance) },
  { label: "Biaya", num: true, help: "Biaya program per tahun", render: (r) => rp(r.cost) },
];

function totals(d) {
  const t = d.total;
  const net = t.net;
  return `<div class="sim-kpis">
    ${kpi("Terukur di produksi", rp(t.production?.est), t.since ? `Sejak ${esc(fmtDate(t.since))} · tanpa hitung ganda` : "Belum ada kebijakan produksi", "", true)}
    ${kpi("Run-rate tahunan", rp(t.run_rate?.est), t.run_rate ? `Batas bawah ${rp(t.run_rate.ci[0])}` : "—")}
    ${kpi("Net Value Created", rp(net?.est), net ? (net.cost_set ? `Hati-hati ${rp(net.conservative)}` : "Biaya program belum ditetapkan") : "—")}
    ${kpi("Tervalidasi Finance", rp(t.finance), d.finance_rows ? `${num(d.finance_rows)} catatan` : "Belum ada")}
  </div>`;
}

function notes(d) {
  const out = [];
  if (d.total.overlap) out.push(`Jumlah per mesin melebihi total ${rp(d.total.overlap)} karena member tumpang tindih. Yang diklaim adalah total.`);
  if (!d.costs_set) out.push("Biaya program per mesin belum ditetapkan manajemen.");
  if (!d.finance_rows) out.push("Belum ada nilai yang divalidasi Finance.");
  return out.length ? `<ul class="small muted" style="margin:12px 0 0;padding-left:18px">${out.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
}

function nbo(d) {
  const n = d.nbo || {};
  const v = n.value;
  const head = `<div class="card-h" style="margin:0 0 8px"><span class="small muted">${esc(cap(n.reason))}</span><span class="pill ${n.active ? "pos" : "idle"}">${n.active ? "Aktif" : "Tidur"}</span></div>`;
  if (!v) return head;
  const rows = [["Nilai bersih per member", `${rp(v.value_policy)} vs ${rp(v.value_logged)} sekarang`],
    ["Selisih", `${rp(v.diff)} · batas bawah ${rp(v.lower)}`],
    ["Segmen", n.segmentation === "lifecycle" ? "Tahap pelanggan" : "RFM"],
    ["Eksperimen selesai", num(n.experiments)], ["Eksplorasi", pct(n.explore_share, 0)]];
  const seg = d.nbo_weights.length ? table(d.nbo_weights, [{ label: "Segmen", key: "segment" },
    { label: "Aksi utama", render: (r) => esc(r.action === "tanpa_aksi" ? "Tanpa aksi" : r.action) },
    { label: "Porsi", num: true, render: (r) => pct(r.share, 0) }]) : "";
  return head + rows.map(([a, b]) => `<div class="field" style="grid-template-columns:minmax(0,1fr) auto;padding:8px 0"><span class="small muted">${esc(a)}</span><b class="small">${esc(b)}</b></div>`).join("") + seg;
}

export async function render(root, ctx) {
  const d = await ctx.store.get("ledger");
  root.innerHTML = `<p class="small muted" style="margin-top:0">Nilai bersih per tingkat bukti · per ${esc(fmtDate(d.as_of))}</p>
    ${totals(d)}
    <div class="mt">${card("Per mesin", table(d.engines, COLS) + notes(d), { sub: "EXE" })}</div>
    <div class="mt">${card("Aksi terbaik per member", nbo(d), { sub: "NBO" })}</div>`;
}
