import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, kpi, pill, table } from "../core/ui.js";

export const PHASES = { 1: "Fase 1 · peluang beli", 2: "Fase 2 · uplift", 3: "Fase 3 · bandit diskon" };
export const DECISION = {
  SCALE_UP_CONTROLLED: ["Diperluas", "pos"], STOP_EARLY_EFFICACY: ["Terbukti untung", "pos"],
  STOP_IMMATERIAL: ["Untung, di bawah ambang", "warn"], STOP_NEGLIGIBLE: ["Dampak kecil", "neg"],
  STOP_NEGATIVE: ["Rugi", "neg"], STOP_EARLY_HARM: ["Rugi, dihentikan awal", "neg"],
  REDESIGN_BELOW_HURDLE: ["Rancang ulang", "warn"], UNDERPOWERED: ["Kurang data", "warn"],
  SUSPEND_GUARDRAIL: ["Dihentikan guardrail", "neg"],
};
const STATUS = { IDLE: ["Menunggu kandidat", "idle"], NO_GO: ["Tidak ada yang layak", "warn"], RUNNING_STAGE1: ["Uji gelombang 1", "info"],
  RUNNING_STAGE2: ["Uji gelombang 2", "info"], WAIT_COHORT2: ["Menunggu gelombang 2", "info"], PRODUCTION: ["Produksi", "pos"],
  SUSPENDED: ["Dihentikan sementara", "neg"] };
const SOURCES = { complement: "Pelengkap", discovery: "Penemuan" };
const BASKETS = { tetap: "keranjang tetap", bervariasi: "keranjang bervariasi" };

export const statusPill = (s) => { const [l, t] = STATUS[s] || [s || "Belum berjalan", "idle"]; return `<span class="pill ${t}">${esc(l)}</span>`; };
export const decisionPill = (s) => { const [l, t] = DECISION[s] || [s || "—", "idle"]; return `<span class="pill ${t}">${esc(l)}</span>`; };
export const rpm = (v) => (v === null || v === undefined ? "—" : rpShort(v));
const ci = (c) => (c && c.length === 2 ? `${rpm(c[0])} s.d. ${rpm(c[1])}` : "");

export function segLabel(k) {
  const [a, b] = String(k).split("|");
  if (SOURCES[a]) return `${SOURCES[a]}${b ? " · " + (BASKETS[b] || b) : ""}`;
  return String(k).replace(/\|/g, " · ").replace(/_/g, " ");
}

export function projection(p) {
  if (!p) return card("Proyeksi uang bila diteruskan", `<div class="small muted">Muncul setelah uji pertama mencapai keputusan.</div>`);
  return card("Proyeksi uang bila diteruskan · 12 bulan", `<div class="row cols-3">
      ${kpi("Hati-hati", esc(rpm(p.conservative_rp)), "Batas bawah rentang keyakinan")}
      ${kpi("Taksiran", esc(rpm(p.estimate_rp)), "Estimasi titik", "", true)}
      ${kpi("Optimis", esc(rpm(p.optimistic_rp)), "Batas atas rentang keyakinan")}</div>
    <div class="small muted" style="margin-top:10px">${num(p.recipients_per_rollout)} member per putaran · ${num(p.rollouts, 1)} putaran per tahun. Keputusan memakai angka hati-hati.</div>`,
  { help: "Efek per member dari uji acak dikalikan jumlah penerima dan jumlah putaran setahun." });
}

function phaseCard(k, name, state, tone, stats) {
  return `<div class="card" style="margin:0"><div class="card-h"><h3>${esc(k)} · ${esc(name)}</h3><span class="pill ${tone}">${esc(state)}</span></div>
    ${stats.map(([a, b]) => `<div class="field" style="grid-template-columns:minmax(0,1fr) auto;padding:8px 0"><span class="small muted">${esc(a)}</span><b class="small">${esc(b)}</b></div>`).join("")}</div>`;
}

export function mlPanel(d) {
  const a = d.active?.ml;
  const done = (d.experiments || []).filter((e) => e.ml_phase);
  const champ = (d.production || []).find((p) => p.role === "juara");
  if (!a && !done.length && !champ) return "";
  const latest = a || [...done].reverse().find((e) => e.evaluation?.ml)?.evaluation?.ml || {};
  const cur = a ? a.phase : null;
  const finished = new Set(done.filter((e) => e.decision).map((e) => e.ml_phase));
  const st = (n) => (champ && champ.ml_phase === n ? ["Juara · produksi", "pos"] : cur === n ? [a.challenger_of ? "Penantang · diuji" : "Diuji", "info"]
    : finished.has(n) ? ["Selesai", "idle"] : ["Menunggu", "idle"]);
  const p = latest.propensity || {};
  const u = latest.uplift_validation || {};
  const ec = latest.early_check;
  const sh = latest.discount_shares || {};
  const arms = [...done].reverse().find((e) => e.evaluation?.discount_results)?.evaluation?.discount_results || [];
  const cards = [
    phaseCard("Fase 1", "Model peluang beli", ...st(1), [["AUC uji di luar waktu", p.auc != null ? num(p.auc, 3) : (p.reason || "—")],
      ["Baris latih member App", num(p.rows_app || 0)], ["Baris latih member non-App", num(p.rows_non_app || 0)]]),
    phaseCard("Fase 2", "Model uplift", ...st(2), [["Validasi", u.ok === undefined ? "Belum dicoba" : u.ok ? "Lolos" : (u.reason || "Belum lolos")],
      ["Separuh atas / bawah", u.top_half_effect != null ? `${rpm(u.top_half_effect)} / ${rpm(u.bottom_half_effect)}` : "—"],
      ["Pengecekan awal", ec ? (ec.ok ? "Kemungkinan lolos" : "Belum lolos") : "—"]]),
    phaseCard("Fase 3", "Bandit diskon", ...st(3), [["Porsi diskon", Object.keys(sh).length ? Object.entries(sh).sort().map(([k, v]) => `${k.replace("diskon_", "")}% ${pct(v, 0)}`).join(" · ") : "—"],
      ["Hasil per diskon", arms.length ? arms.map((r) => `${r.discount_pct}% ${rpm(r.est)}`).join(" · ") : "—"],
      ["Juara saat ini", champ ? `${champ.experiment_id} (${champ.ml_phase ? PHASES[champ.ml_phase] : "aturan"})` : "Belum ada"]]),
  ];
  return card("Machine learning", `<div class="row cols-3">${cards.join("")}</div>`,
    { help: "Fase berikutnya aktif otomatis setelah uji fase sebelumnya selesai dan modelnya lolos validasi. Pemenang berjalan di produksi sebagai juara; fase berikutnya diuji pada sebagian member sebagai penantang." });
}

export function active(a) {
  if (!a) return card("Uji berjalan", `<div class="small muted">Tidak ada uji yang sedang berjalan.</div>`);
  const steps = [["Gelombang 1 dimulai", a.t0_c1], ["Evaluasi 1", a.c1_end], ["Gelombang 2 dimulai", a.t0_c2], ["Evaluasi 2", a.c2_end]]
    .map(([k, v]) => `<span class="pill ${v ? "info" : "idle"}">${esc(k)} · ${esc(v ? fmtDate(v) : "belum")}</span>`).join(" ");
  const lad = (a.ladder || []).map((s) => `Gelombang ${s.cohort}: ${s.sent ? `${num(s.returned || 0)} membeli setelah pengingat, ${num(s.vouchers || 0)} menerima voucher` : `voucher dijadwalkan ${fmtDate(s.due)}`}`);
  return card(`Uji berjalan · ${a.experiment_id}`, `<div style="display:flex;flex-wrap:wrap;gap:6px">${steps}</div>
    <div class="small" style="margin-top:12px">${esc(String(a.category || "").replace(/_/g, " "))}${a.discount_pct ? ` · diskon ${num(a.discount_pct)}%` : ""} · desain ${esc(a.design || "—")} · ${num(a.n_target_s1 || 0)} member prioritas · ukur ${num(a.post_days || 0)} hari</div>
    ${lad.length ? `<div class="small muted" style="margin-top:8px">${lad.map(esc).join("<br>")}</div>` : ""}
    ${a.rationale ? `<div class="sim-note" style="margin-top:12px">${esc(a.rationale)}</div>` : ""}`);
}

export function experiments(list) {
  if (!list.length) return card("Riwayat uji", `<div class="small muted">Belum ada uji.</div>`);
  return card("Riwayat uji", table([...list].reverse(), [
    { label: "Uji", render: (e) => `<b class="small">${esc(e.experiment_id)}</b><div class="small muted">${esc(fmtDate(e.registered_at))}</div>` },
    { label: "Kategori", render: (e) => `<span class="small">${esc(String(e.category || "").replace(/_/g, " "))}${e.discount_pct ? ` · ${num(e.discount_pct)}%` : ""}</span>` },
    { label: "ML", render: (e) => `<span class="small">${e.ml_phase ? esc(PHASES[e.ml_phase]) : "—"}</span>` },
    { label: "Keputusan", render: (e) => (e.decision ? decisionPill(e.decision) : `<span class="pill info">Berjalan</span>`) },
    { label: "Efek / member", num: true, render: (e) => `${esc(rpm(e.est))}<div class="small muted">${esc(ci(e.ci))}</div>` },
    { label: "Status", render: (e) => `<span class="small">${esc(e.status || "")}</span>` },
  ]), { help: "Efek per member adalah margin bersih kelompok voucher dikurangi kelompok kontrol, dengan rentang keyakinan 95%." });
}

export function candidates(c) {
  if (!c?.rows?.length) return "";
  return card(`Kandidat terakhir · ${fmtDate(c.date)}`, table(c.rows, [
    { label: "Kandidat", render: (r) => `<span class="small">${esc([r.anchor, r.category].filter(Boolean).join(" → ").replace(/_/g, " "))}</span>` },
    { label: "Diskon", num: true, render: (r) => (r.discount_pct != null ? num(r.discount_pct) + "%" : "—") },
    { label: "Eligible", num: true, render: (r) => num(r.n_eligible || 0) },
    { label: "Efek realistis", num: true, render: (r) => esc(rpm(r.plausible_effect)) },
    { label: "Efek minimum terdeteksi", num: true, render: (r) => esc(rpm(r.MDE_theta_H)) },
    { label: "Rasio", num: true, render: (r) => (r.detectability_ratio != null ? num(r.detectability_ratio, 2) : "—") },
    { label: "Status", render: (r) => pill(r.status) },
  ]), { help: "Kandidat diuji hanya bila efek realistisnya cukup besar untuk dibuktikan (rasio minimal 1,00)." });
}

export function groups(title, res, help) {
  const rows = Object.entries(res || {}).map(([k, v]) => ({ k, ...v })).sort((a, b) => b.total - a.total);
  if (!rows.length) return "";
  return card(title, table(rows, [
    { label: "Kelompok", render: (r) => `<b class="small">${esc(segLabel(r.k))}</b>` },
    { label: "Voucher", num: true, render: (r) => num(r.n_treated) },
    { label: "Kontrol", num: true, render: (r) => num(r.n_control) },
    { label: "Margin bersih / member", num: true, render: (r) => `${esc(rpm(r.est))}<div class="small muted">${esc(ci(r.ci))}</div>` },
    { label: "Total", num: true, render: (r) => `<b style="color:var(${r.total >= 0 ? "--pos" : "--neg"})">${esc(rpm(r.total))}</b>` },
    { label: "Status", render: (r) => `<span class="pill ${r.harmful ? "neg" : r.total > 0 ? "pos" : "idle"}">${r.harmful ? "Dikeluarkan" : r.total > 0 ? "Untung" : "Belum untung"}</span>` },
  ]), { help });
}

export function production(list) {
  if (!list.length) return "";
  return card("Produksi", table(list, [
    { label: "Kebijakan", render: (p) => `<b class="small">${esc(p.experiment_id)}</b>` },
    { label: "Peran", render: (p) => `<span class="pill ${p.role === "juara" ? "pos" : "idle"}">${esc(p.role)}</span>` },
    { label: "ML", render: (p) => `<span class="small">${p.ml_phase ? esc(PHASES[p.ml_phase]) : "aturan"}</span>` },
    { label: "Sejak", render: (p) => `<span class="small">${esc(fmtDate(p.since))}${p.retired ? ` s.d. ${esc(fmtDate(p.retired))}` : ""}</span>` },
    { label: "Efek / member", num: true, render: (p) => esc(rpm(p.est)) },
  ]), { help: "Juara berjalan setiap 14 hari dengan global holdout. Kebijakan yang digantikan tetap tercatat untuk audit dan rollback." });
}
