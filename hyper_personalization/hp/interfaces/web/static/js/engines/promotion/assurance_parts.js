import { esc, fmtDate, num } from "../../core/dom.js";
import { pill, table } from "../../core/ui.js";

const pct = (v) => (v === null || v === undefined ? "—" : `${num(v * 100, 1)}%`);
const rp = (v) => (v === null || v === undefined ? "—" : `Rp${num(v, 0)}`);
const STEP = { delivered: "Terkirim", viewed: "Dilihat", redeemed: "Ditukar" };
const UNMON = { stockout: "Stockout", opt_out: "Opt-out", complaint: "Komplain", delivered: "Terkirim", viewed: "Dilihat",
  redeemed: "Ditukar" };
const EVENT = { GUARDRAIL_STORE_BLOCK: "Toko diblokir dari offer baru", GUARDRAIL_UNMONITORED: "Guardrail belum terpantau",
  DECISION: "Keputusan eksperimen", DELIVERY_ALERT: "Pengiriman voucher gagal", CONTAMINATION: "Kontaminasi pembanding",
  EXPOSURE_UNMONITORED: "Funnel belum terpantau", FAIRNESS_CHECK: "Laporan fairness", POLICY_REGISTERED: "Kebijakan terdaftar",
  DRIFT_CHECK: "Pemeriksaan drift", DRIFT_ALERT: "Drift melewati batas", HOLDOUT_EVAL: "Evaluasi global holdout",
  PRODUCTION_STOP: "Kebijakan produksi dihentikan", PRODUCTION_ROLLOUT: "Rollout produksi", LAUNCH: "Eksperimen diluncurkan",
  DATA_STALE: "Data transaksi terlambat", DATA_RECOVERED: "Data transaksi lengkap kembali",
  PRODUCTION_STORE_BLOCK: "Toko diblokir dari rollout produksi", PRODUCTION_GUARDRAIL_UNMONITORED: "Guardrail produksi belum terpantau",
  PORTFOLIO_EVAL: "Nilai kumulatif vs holdout", BIA_TUNED: "Half-life Buy It Again ditetapkan",
  FAIRNESS_BENEFIT: "Dampak per kelompok dievaluasi", CONTACT_CAP_BREACH: "Batas frekuensi kontak terlampaui",
  GUARDRAIL_STORE_RELEASE: "Blokir toko dilepas", PRODUCTION_STORE_RELEASE: "Blokir toko produksi dilepas",
  GUARDRAIL_STOCKOUT_SYSTEMIC: "Stockout naik serentak di banyak toko" };
const ALERT = new Set(["GUARDRAIL_STORE_BLOCK", "DELIVERY_ALERT", "CONTAMINATION", "DRIFT_ALERT", "PRODUCTION_STOP", "DATA_STALE", "PRODUCTION_STORE_BLOCK", "CONTACT_CAP_BREACH", "GUARDRAIL_STOCKOUT_SYSTEMIC"]);
const LEVEL = { stabil: "pos", waspada: "warn", alert: "neg", "tidak terukur": "idle" };

export const chips = (list) => list.length ? `<div class="as-chips">${list.map((x) => `<span class="pill plain idle">${esc(UNMON[x] || x)}</span>`).join("")}</div>` : "";

export function freshness(f) {
  if (!f) return "";
  const lag = f.lag_days === null || f.lag_days === undefined ? "tidak ada data" : `terlambat ${num(f.lag_days)} hari`;
  return f.stale ? `<div class="err">Data transaksi lengkap terakhir ${esc(fmtDate(f.through))} (${lag}, batas ${num(f.max_lag_days)} hari). Mesin menahan peluncuran, evaluasi, dan rollout sampai data lengkap kembali.</div>`
    : `Data transaksi lengkap s.d. <b>${esc(fmtDate(f.through))}</b> (${lag}).`;
}

export function guardrail(a) {
  if (!a) return `<p class="muted small as-empty">Tidak ada eksperimen yang sedang berjalan.</p>`;
  return guardStatus(a.guardrail, "eksperimen diluncurkan");
}

export function guardStatus(g, start) {
  if (!g.checked) return `<p class="muted small as-empty">Pemantauan harian dimulai sehari setelah ${start} (${esc(fmtDate(g.since))}).</p>`;
  const status = g.suspend.length ? pill("SUSPEND", "Suspend") : g.blocked_stores.length ? pill("POSTPONE", "Toko diblokir") : pill("PASS", "Aman");
  const metrics = Object.entries(g.metrics).map(([k, v]) => `<div class="as-kv"><span>${esc(k.replaceAll("_", " "))}</span><b>${num(v, 4)}</b></div>`).join("");
  return `<div class="as-row">${status}<span class="small muted">per ${esc(fmtDate(g.as_of))}</span></div>
    ${metrics ? `<div class="as-kvs">${metrics}</div>` : ""}
    ${g.blocked_stores.length ? `<p class="small">Toko diblokir dari offer baru: <b>${g.blocked_stores.map(esc).join(", ")}</b></p>` : ""}
    ${g.suspend.map((s) => `<div class="err">${esc(s)}</div>`).join("")}
    ${g.unmonitored.length ? `<p class="small muted as-gap">Belum terpantau karena sumber data belum tersedia:</p>${chips(g.unmonitored)}` : ""}`;
}

export function funnel(a) {
  const x = a?.exposure;
  if (!x) return `<p class="muted small as-empty">Funnel dihitung setiap hari setelah eksperimen diluncurkan.</p>`;
  const f = x.funnel;
  const bar = (label, n, rate) => `<div class="as-fun"><span>${esc(label)}</span>
    <div class="as-track">${rate === null || rate === undefined ? `<i class="none"></i>` : `<i style="width:${Math.max(rate * 100, 1)}%"></i>`}</div>
    <b>${rate === null || rate === undefined ? "tidak terpantau" : `${num(n)} · ${pct(rate)}`}</b></div>`;
  return bar("Ditetapkan", f.assigned, 1) + Object.entries(STEP).map(([k, l]) => bar(l, f[k], f[`${k}_rate`])).join("")
    + (x.contamination ? `<div class="err">Kontaminasi: ${num(x.contamination)} member pembanding menukar voucher.</div>` : "")
    + (x.delivery_failure?.flagged ? `<div class="err">Pengiriman gagal ${pct(x.delivery_failure.rate)}; daftar sinkron ulang sudah dikirim ke App team.</div>` : "");
}

export function fairness(f, rows) {
  if (!f) return `<p class="muted small as-empty">Laporan fairness dibuat saat eksperimen diluncurkan dan setiap rollout produksi.</p>`;
  const head = `<div class="as-row">${f.flags.length ? pill("POSTPONE", `${f.flags.length} peringatan`) : pill("PASS", "Tidak ada ketimpangan")}
    <span class="small muted">akses keseluruhan ${pct(f.overall_access_rate)} · kedalaman diskon ${f.uniform_discount_depth ? "seragam" : "berbeda"}</span></div>`;
  const flags = f.flags.map((x) => `<div class="err">${esc(x)}</div>`).join("");
  return head + flags + (rows?.length ? table(rows, [
    { label: "Dimensi", key: "dimension" }, { label: "Kelompok", key: "group" },
    { label: "Coverage", num: true, render: (r) => pct(r.coverage_rate), help: "Porsi member yang memenuhi syarat. Dilaporkan terpisah dan bukan ukuran fairness." },
    { label: "Eligible", num: true, render: (r) => num(r.n_eligible) },
    { label: "Akses", num: true, render: (r) => pct(r.access_rate) },
    { label: "Rasio", num: true, render: (r) => `${r.flagged ? "⚠ " : ""}${num(r.access_ratio, 2)}` }]) : "");
}

export function fairnessBenefit(b) {
  if (!b) return `<p class="muted small as-empty">Dampak per kelompok dihitung saat eksperimen dievaluasi.</p>`;
  const het = Object.entries(b.heterogeneity || {}).filter(([, h]) => h.df).map(([k, h]) =>
    `<div class="as-kv"><span>${esc(k)}</span><b>${h.p_value < 0.05 ? "berbeda nyata" : "tidak berbeda nyata"} (p ${num(h.p_value, 3)})</b></div>`).join("");
  return `<div class="as-row">${b.flags.length ? pill("POSTPONE", `${b.flags.length} kelompok dirugikan`) : pill("PASS", "Tidak ada kelompok dirugikan")}
      <span class="small muted">${esc(b.experiment_id)} tahap ${num(b.stage)} · per ${esc(fmtDate(b.as_of))} · ${num(b.n_targeted)} member target</span></div>
    ${b.flags.map((x) => `<div class="err">${esc(x)}</div>`).join("")}
    ${het ? `<div class="as-kvs">${het}</div>` : ""}
    ${table(b.table, [{ label: "Dimensi", key: "dimension" }, { label: "Kelompok", key: "group" },
      { label: "Member", num: true, render: (r) => num(r.n_accounts) },
      { label: "Dampak bersih", num: true, render: (r) => `${r.flagged ? "⚠ " : ""}${rp(r.effect_net)}`, help: "Selisih kontribusi bersih treatment vs kontrol di kelompok ini, per member, setelah biaya." },
      { label: "CI 95%", num: true, render: (r) => `${rp(r.ci_low)} s.d. ${rp(r.ci_high)}` }])}
    <p class="small muted">Nilai diskon yang benar-benar ditukar per kelompok menyusul setelah data redeem POS tersedia.</p>`;
}

export function contact(c) {
  if (!c) return `<p class="muted small as-empty">Ledger kontak terisi setelah mesin mengirim offer pertama.</p>`;
  const by = Object.entries(c.locked_by || {}).map(([k, v]) => ({ source: k, n: v }));
  return `<div class="as-row">${c.breaches ? pill("SUSPEND", `${num(c.breaches)} member melewati batas`) : pill("PASS", "Batas frekuensi terjaga")}
      <span class="small muted">per ${esc(fmtDate(c.as_of))} · maks ${num(c.max_offers_per_window)} offer per ${num(c.window_days)} hari · ${c.one_action_at_a_time ? "satu aksi utama" : "aksi paralel diizinkan"} · ${num(c.experiment_slots)} slot</span></div>
    <div class="as-kvs"><div class="as-kv"><span>Member menerima offer dalam periode</span><b>${num(c.members_contacted)}</b></div>
      <div class="as-kv"><span>Member di batas</span><b>${num(c.members_at_cap)}</b></div>
      <div class="as-kv"><span>Offer terbanyak per member</span><b>${num(c.max_offers_member)}</b></div>
      <div class="as-kv"><span>Member terkunci aksi lain</span><b>${num(c.members_locked)}</b></div></div>
    ${by.length ? table(by, [{ label: "Dikunci oleh", key: "source" }, { label: "Member", num: true, render: (r) => num(r.n) }]) : ""}`;
}

export function opsRuns(list) {
  if (!list?.length) return `<p class="muted small as-empty">Belum ada run harian. Jadwalkan <code>scripts/register_daily_task.ps1</code> di server mesin.</p>`;
  return table(list, [{ label: "Tanggal", render: (r) => esc(fmtDate(r.as_of)) },
    { label: "Status", render: (r) => r.ok ? pill("PASS", "Berhasil") : pill("SUSPEND", "Gagal") },
    { label: "Langkah", render: (r) => r.steps.map((s) => `${esc(s.step)} ${esc(s.status)}${s.error ? `: ${esc(s.error)}` : ""}`).join("<br>") },
    { label: "Alert", render: (r) => r.alerts.length ? r.alerts.map(esc).join("<br>") : "—" }]);
}

export function registry(list) {
  if (!list?.length) return `<p class="muted small as-empty">Belum ada kebijakan yang terdaftar.</p>`;
  return table(list, [
    { label: "Versi kebijakan", render: (r) => `<code>${esc(r.policy_version)}</code>` },
    { label: "Kategori", key: "category" }, { label: "Status", render: (r) => esc(r.status) },
    { label: "Terdaftar", render: (r) => esc(fmtDate(r.registered_at)) },
    { label: "Versi kode", render: (r) => `<code>${esc(r.code_version)}</code>` },
    { label: "", render: (r) => `<button class="btn ghost as-card" data-i="${list.indexOf(r)}">Model card</button>` }]);
}

export function production(list) {
  if (!list?.length) return `<p class="muted small as-empty">Belum ada kebijakan di produksi. Evaluasi holdout dan drift dimulai setelah keputusan scale-up.</p>`;
  return list.map((p) => {
    const h = p.holdout.at(-1);
    return `<div class="as-prod"><div class="as-row"><b>${esc(p.category)}</b><span class="small muted">produksi sejak ${esc(fmtDate(p.since))} · ${num(p.rollouts)} rollout</span>
      ${p.drift ? `<span class="pill ${LEVEL[p.drift.level] || "idle"}">Drift ${esc(p.drift.level)}</span>` : ""}</div>
      ${p.guardrail ? `<div class="as-sub"><span class="small muted">Guardrail rollout</span>${guardStatus(p.guardrail, "rollout")}</div>` : ""}
      <p class="small">${h ? `Holdout ${esc(fmtDate(h.as_of))}: <b>${esc(h.verdict)}</b>, efek ${rp(h.est)} per member (CI ${rp(h.ci?.[0])} s.d. ${rp(h.ci?.[1])})${h.waiting_for_discount ? " · tanda menunggu diskon" : ""}`
        : "Evaluasi holdout pertama setelah 28 hari produksi."}</p></div>`;
  }).join("");
}

const VERDICT = { POSITIVE: ["PASS", "Menambah kontribusi"], NEGATIVE: ["SUSPEND", "Mengurangi kontribusi"],
  INCONCLUSIVE: ["POSTPONE", "Belum terbukti"] };

export function portfolio(f) {
  if (!f) return `<p class="muted small as-empty">Nilai kumulatif dihitung saat evaluasi global holdout pertama, 28 hari setelah kebijakan masuk produksi.</p>`;
  const [code, label] = VERDICT[f.verdict] || ["POSTPONE", f.verdict];
  const t = f.per_member, inc = f.incremental_total;
  return `<div class="as-row">${pill(code, label)}<span class="small muted">${esc(fmtDate(f.since))} s.d. ${esc(fmtDate(f.as_of))} · ${num(f.n_policies)} kebijakan · ${num(f.n_production)} member vs ${num(f.n_holdout)} holdout</span></div>
    <div class="as-kvs"><div class="as-kv"><span>Per member</span><b>${rp(t.est)}</b></div>
      <div class="as-kv"><span>CI 95% per member</span><b>${rp(t.ci[0])} s.d. ${rp(t.ci[1])}</b></div>
      <div class="as-kv"><span>Nilai tambah total</span><b>${rp(inc.est)}</b></div>
      <div class="as-kv"><span>Batas bawah (business case)</span><b>${rp(inc.ci[0])}</b></div></div>
    ${table(f.policies, [{ label: "Kebijakan", key: "category" }, { label: "Status", render: (r) => esc(r.status) },
      { label: "Sejak", render: (r) => esc(fmtDate(r.since)) }, { label: "Member", num: true, render: (r) => num(r.n_members) },
      { label: "Evaluasi terakhir", render: (r) => r.last ? `${esc(r.last.verdict)} · ${rp(r.last.est)}` : "belum dievaluasi" }])}
    ${economics(f.economics)}`;
}

function economics(e) {
  if (!e) return "";
  const rows = Object.values(e.measures || {});
  const a = e.active_rate, s = e.spend || {};
  const ratio = e.contribution_per_discount === null || e.contribution_per_discount === undefined ? "belum terukur" : rp(e.contribution_per_discount);
  return `<div class="as-sub"><span class="small muted">Ekonomi pelanggan per member, produksi vs global holdout</span>
    ${table(rows, [{ label: "Ukuran", key: "label" }, { label: "Selisih", num: true, render: (r) => rp(r.est) },
      { label: "CI 95%", num: true, render: (r) => `${rp(r.ci[0])} s.d. ${rp(r.ci[1])}` },
      { label: "Total produksi", num: true, render: (r) => rp(r.est * e.n_production) }])}
    <div class="as-kvs"><div class="as-kv"><span>${esc(a.label)}: produksi vs holdout</span><b>${pct(a.production)} vs ${pct(a.holdout)}</b></div>
      <div class="as-kv"><span>Selisih retensi (CI 95%)</span><b>${num(a.est * 100, 1)} poin (${num(a.ci[0] * 100, 1)} s.d. ${num(a.ci[1] * 100, 1)})</b></div>
      <div class="as-kv"><span>Kontribusi per Rp1 diskon tambahan</span><b>${ratio}</b></div>
      <div class="as-kv"><span>Eksposur diskon maksimum</span><b>${rp((s.experiment_max_rp || 0) + (s.production_max_rp || 0))}</b></div></div>
    <p class="small muted">Dari transaksi POS (ITT). Voucher yang benar-benar ditukar menyusul setelah promo_id POS tercatat; CLV menunggu model churn.</p></div>`;
}

export function biaBacktest(r) {
  if (!r.available) return `<p class="muted small as-empty">Backtest belum tersedia (${esc(r.reason || "")}). Mesin menjalankannya saat menyiapkan paket App.</p>`;
  const h = r.hit_rate, rc = r.recall;
  return `<div class="as-row">${r.beats_popular ? pill("PASS", "Mengalahkan populer") : pill("POSTPONE", "Belum terbukti")}
      <span class="small muted">per ${esc(fmtDate(r.as_of))} · ${num(h.n_accounts)} member · horizon ${num(r.horizon_days)} hari · half-life ${num(r.half_life_days)} hari</span></div>
    <div class="as-kvs"><div class="as-kv"><span>Hit rate@${r.k} personal</span><b>${pct(h.personal)}</b></div>
      <div class="as-kv"><span>Hit rate@${r.k} populer</span><b>${pct(h.popular)}</b></div>
      <div class="as-kv"><span>Selisih (CI 95%)</span><b>${pct(h.diff)} (${pct(h.ci[0])} s.d. ${pct(h.ci[1])})</b></div>
      <div class="as-kv"><span>Recall@${r.k} personal vs populer</span><b>${pct(rc.personal)} vs ${pct(rc.popular)}</b></div></div>
    ${table(r.per_fold, [{ label: "Titik potong", render: (f) => esc(fmtDate(f.cutoff)) }, { label: "Member", num: true, render: (f) => num(f.n_accounts) },
      { label: "Hit personal", num: true, render: (f) => pct(f.hit_personal) }, { label: "Hit populer", num: true, render: (f) => pct(f.hit_popular) }])}
    <p class="small muted">Half-life dipilih dari periode tuning, lalu diuji pada periode setelahnya. ${r.source === "mesin" ? "Daftar Buy It Again di paket App memakai half-life ini; mesin mengulang backtest setiap 28 hari." : "Hasil backtest manual."} Metrik ini mengukur ketepatan prediksi beli ulang, bukan dampak incremental.</p>`;
}

export function events(list) {
  if (!list?.length) return `<p class="muted small as-empty">Belum ada peristiwa.</p>`;
  return `<div class="as-events">${list.map((e) => `<div class="as-ev ${ALERT.has(e.event) ? "alert" : ""}"><span>${esc(fmtDate(e.date))}</span>
    <b>${esc(EVENT[e.event] || e.event)}</b><span class="small muted">${esc(e.experiment_id || e.category || e.ref || "")}</span></div>`).join("")}</div>`;
}
