import { esc, fmtDate, num, pct, rpShort } from "../core/dom.js";
import { card, kpi, pill, table } from "../core/ui.js";

export const PHASES = { 1: "Peluang beli", 2: "Uplift", 3: "Bandit diskon" };
const PHASE1 = { bundle: "Peluang beli bersama", winback: "Peluang kembali", loyalty: "Peluang beli + risiko menjauh",
  supplier: "Peluang beli SKU promo" };
const pairName = (k) => String(k || "").split("|").join(" + ").replace(/_/g, " ");
export const DECISION = {
  SCALE_UP_CONTROLLED: ["Diperluas", "pos"], STOP_EARLY_EFFICACY: ["Efektif", "pos"],
  STOP_IMMATERIAL: ["Efektif · di bawah ambang", "warn"], STOP_NEGLIGIBLE: ["Tidak signifikan", "neg"],
  STOP_NEGATIVE: ["Merugi", "neg"], STOP_EARLY_HARM: ["Dihentikan dini", "neg"],
  REDESIGN_BELOW_HURDLE: ["Rancang ulang", "warn"], UNDERPOWERED: ["Data kurang", "warn"],
  SUSPEND_GUARDRAIL: ["Ditangguhkan", "neg"],
};
const STATUS = { IDLE: ["Siaga", "idle"], NO_GO: ["Tidak ada kandidat", "warn"], RUNNING_STAGE1: ["Uji · gelombang 1", "info"],
  RUNNING_STAGE2: ["Uji · gelombang 2", "info"], WAIT_COHORT2: ["Menunggu gelombang 2", "info"], PRODUCTION: ["Produksi", "pos"],
  SUSPENDED: ["Ditangguhkan", "neg"] };
const SOURCES = { complement: "Pelengkap", discovery: "Penemuan" };
const BASKETS = { tetap: "keranjang tetap", bervariasi: "keranjang bervariasi" };

export const statusPill = (s) => { const [l, t] = STATUS[s] || [s || "Siaga", "idle"]; return `<span class="pill ${t}">${esc(l)}</span>`; };
export const decisionPill = (s) => { const [l, t] = DECISION[s] || [s || "—", "idle"]; return `<span class="pill ${t}">${esc(l)}</span>`; };
export const rpm = (v) => (v === null || v === undefined ? "—" : rpShort(v));
const ci = (c) => (c && c.length === 2 ? `${rpm(c[0])} – ${rpm(c[1])}` : "");
const none = (t) => `<div class="small muted">${esc(t)}</div>`;

export function segLabel(k) {
  const [a, b] = String(k).split("|");
  if (SOURCES[a]) return `${SOURCES[a]}${b ? " · " + (BASKETS[b] || b) : ""}`;
  return String(k).replace(/\|/g, " · ").replace(/_/g, " ");
}

export function projection(p) {
  if (!p) return card("Proyeksi 12 bulan", none("Belum tersedia"));
  return card("Proyeksi 12 bulan", `<div class="row cols-3">
      ${kpi("Konservatif", esc(rpm(p.conservative_rp)))}
      ${kpi("Estimasi", esc(rpm(p.estimate_rp)), "", "", true)}
      ${kpi("Optimis", esc(rpm(p.optimistic_rp)))}</div>
    <div class="small muted" style="margin-top:10px">${num(p.recipients_per_rollout)} penerima/putaran · ${num(p.rollouts, 1)} putaran/tahun</div>`);
}

function stat(a, b) {
  return `<div class="field" style="grid-template-columns:minmax(0,1fr) auto;padding:8px 0"><span class="small muted">${esc(a)}</span><b class="small">${esc(b)}</b></div>`;
}

function phaseCard(name, state, tone, stats) {
  return `<div class="card" style="margin:0"><div class="card-h"><h3>${esc(name)}</h3><span class="pill ${tone}">${esc(state)}</span></div>
    ${stats.map(([a, b]) => stat(a, b)).join("")}</div>`;
}

const PPI_STAGE = { sleep: ["Tidur", "idle"], challenger: ["Penantang", "info"], adopted: ["Aktif", "pos"] };

const MODELS = [["propensity", "Model peluang"], ["risk", "Model risiko"], ["uplift_validation", "Model uplift"]];

function modelRows(latest, group) {
  return MODELS.map(([k, name]) => [name, latest[k]?.[group]]).filter(([, i]) => i?.available)
    .map(([name, i]) => [name, i.auc_with != null ? `${i.used ? "Dipakai" : "Tidak dipakai"} · AUC ${num(i.auc_without, 3)} → ${num(i.auc_with, 3)}`
      : (i.used ? "Dipakai" : "Tidak dipakai")]);
}

const isOn = (rows) => rows.some(([, v]) => String(v).startsWith("Dipakai") || v === "Aktif" || v === "Penantang");

function ppiCard(d, latest) {
  const rows = modelRows(latest, "ppi");
  const sc = d.ppi?.sku_choice;
  if (sc && d.program === "complement") rows.push(["Pilihan SKU", (PPI_STAGE[sc.stage] || [sc.stage])[0]]);
  const pk = d.ppi?.pack;
  if (pk) rows.push(["Ukuran kemasan", `${pk.awake ? "Aktif" : "Tidur"} · data ${pct(pk.coverage, 0)} (syarat ${pct(pk.min, 0)})`]);
  if (!rows.length) return "";
  const on = isOn(rows);
  return phaseCard("Preferensi (PPI)", on ? "Dipakai" : "Tidur", on ? "pos" : "idle", rows);
}

function sowCard(d, latest) {
  const f = d.sow?.features;
  const rows = [];
  if (f) rows.push(["Celah belanja", f.awake ? `${num(f.members)} member terukur` : "Tidur · riwayat belum cukup"]);
  if (f?.top?.length) rows.push(["Urutan celah", f.top.slice(0, 3).map((t) => t.category).join(" · ")]);
  rows.push(...modelRows(latest, "sow"));
  const cc = d.sow?.category_choice;
  if (cc && d.program === "complement") rows.push(["Pilihan kategori", (PPI_STAGE[cc.stage] || [cc.stage])[0]]);
  if (!rows.length) return "";
  const on = isOn(rows);
  return phaseCard("Celah belanja (SOW)", on ? "Dipakai" : f?.awake ? "Terukur" : "Tidur", on ? "pos" : f?.awake ? "info" : "idle", rows);
}

const LC_ORDER = ["baru", "tumbuh", "matang", "menurun", "hilang"];

function lcoCard(d, latest) {
  const sm = d.lco?.summary;
  const rows = [];
  if (sm?.available) {
    const dist = sm.distribution || {};
    const total = LC_ORDER.reduce((a, k) => a + (dist[k] || 0), 0) || 1;
    rows.push(["Sebaran", LC_ORDER.map((k) => `${k} ${pct((dist[k] || 0) / total, 0)}`).join(" · ")]);
    const rr = sm.validity?.return_rate;
    if (rr) rows.push(["Belanja lagi 91 hari", LC_ORDER.filter((k) => rr[k] != null).map((k) => `${k} ${pct(rr[k], 0)}`).join(" · ")]);
  }
  rows.push(...modelRows(latest, "lco"));
  const eff = Object.values(d.lco?.effects || {}).pop();
  if (eff) rows.push(["Efek per tahap", eff.filter((x) => x.available).map((x) => `${x.stage} ${rpShort(x.est)}`).join(" · ") || "Belum cukup"]);
  if (!rows.length) return "";
  const on = isOn(rows);
  return phaseCard("Tahap pelanggan (LCO)", on ? "Dipakai" : sm?.available ? "Terukur" : "Tidur", on ? "pos" : sm?.available ? "info" : "idle", rows);
}

function nboCard(d) {
  const n = d.nbo;
  if (!n || !n.checked) return "";
  const v = n.value;
  const rows = [["Status", n.active ? "Aktif" : "Tidur"], ["Alasan", n.reason || "—"]];
  if (n.experiments != null) rows.push(["Eksperimen selesai", num(n.experiments)]);
  if (v) rows.push(["Nilai per member", `${rpShort(v.value_policy)} vs ${rpShort(v.value_logged)} sekarang`]);
  if (n.segmentation) rows.push(["Segmen", n.segmentation === "lifecycle" ? "Tahap pelanggan" : "RFM"]);
  if (n.active) rows.push(["Eksplorasi", pct(n.explore_share, 0)]);
  return phaseCard("Aksi terbaik (NBO)", n.active ? "Aktif" : "Tidur", n.active ? "pos" : "idle", rows);
}

function momCard(d, latest) {
  const s = d.mom?.summary;
  const rows = [];
  if (s?.available) {
    rows.push(["Misi", s.missions.slice(0, 4).map((m) => `${m.mission} ${pct(m.share, 0)}`).join(" · ")]);
    rows.push(["Transaksi", num(s.trips)]);
  } else if (s) rows.push(["Status", "Tidur · transaksi belum cukup"]);
  rows.push(...modelRows(latest, "mom"));
  if (!rows.length) return "";
  const on = isOn(rows);
  return phaseCard("Misi belanja (MOM)", on ? "Dipakai" : s?.available ? "Terukur" : "Tidur", on ? "pos" : s?.available ? "info" : "idle", rows);
}

function sharedRow(d, latest) {
  const cards = [ppiCard(d, latest), sowCard(d, latest), lcoCard(d, latest), momCard(d, latest), nboCard(d)].filter(Boolean);
  return cards.length ? `<div class="row cols-3" style="margin-top:12px">${cards.join("")}</div>` : "";
}

export function mlPanel(d) {
  const a = d.active?.ml;
  const done = (d.experiments || []).filter((e) => e.ml_phase);
  const champ = (d.production || []).find((p) => p.role === "juara");
  const latest = a || [...done].reverse().find((e) => e.evaluation?.ml)?.evaluation?.ml || {};
  if (!a && !done.length && !champ) {
    const shared = sharedRow(d, latest);
    return shared ? card("Model", shared) : "";
  }
  const cur = a ? a.phase : null;
  const finished = new Set(done.filter((e) => e.decision).map((e) => e.ml_phase));
  const st = (n) => (champ && champ.ml_phase === n ? ["Juara", "pos"] : cur === n ? [a.challenger_of ? "Penantang" : "Diuji", "info"]
    : finished.has(n) ? ["Selesai", "idle"] : ["Antre", "idle"]);
  const p = latest.propensity || {};
  const u = latest.uplift_validation || {};
  const ec = latest.early_check;
  const sh = latest.discount_shares || {};
  const arms = [...done].reverse().find((e) => e.evaluation?.discount_results)?.evaluation?.discount_results || [];
  return card("Model", `<div class="row cols-3">
    ${phaseCard(PHASE1[d.program] || PHASES[1], ...st(1), [...(latest.pair ? [["Pasangan", pairName(latest.pair)]] : []),
      ...(latest.promo ? [["Promo", latest.promo]] : []),
      ["AUC", p.auc != null ? num(p.auc, 3) : "—"],
      ...(latest.risk ? [["AUC risiko menjauh 90 hari", latest.risk.auc != null ? num(latest.risk.auc, 3) : "—"],
        ["Poin bila risiko ≥", latest.risk_cut != null ? pct(latest.risk_cut, 1) : "—"]] : []),
      ["Data latih · App", num(p.rows_app || 0)], ["Data latih · non-App", num(p.rows_non_app || 0)]])}
    ${phaseCard("Uplift", ...st(2), [["Validasi", u.ok === undefined ? "—" : u.ok ? "Lolos" : "Gagal"],
      ["Efek atas / bawah", u.top_half_effect != null ? `${rpm(u.top_half_effect)} / ${rpm(u.bottom_half_effect)}` : "—"],
      ["Cek awal", ec ? (ec.ok ? "Lolos" : "Gagal") : "—"]])}
    ${d.program === "supplier" ? phaseCard("Bandit diskon", "Tidak dipakai", "idle", [["Diskon", "Ditetapkan supplier"],
      ["Juara", champ ? champ.experiment_id : "—"]]) : phaseCard("Bandit diskon", ...st(3), [["Porsi", Object.keys(sh).length ? Object.entries(sh).sort().map(([k, v]) => `${k.replace("diskon_", "")}% ${pct(v, 0)}`).join(" · ") : "—"],
      ["Margin per diskon", arms.length ? arms.map((r) => `${r.discount_pct}% ${rpm(r.est)}`).join(" · ") : "—"],
      ["Juara", champ ? champ.experiment_id : "—"]])}</div>${sharedRow(d, latest)}`);
}

export function active(a) {
  if (!a) return card("Uji aktif", none("Tidak ada"));
  const steps = [["Mulai", a.t0_c1], ["Evaluasi 1", a.c1_end], ["Gelombang 2", a.t0_c2], ["Evaluasi 2", a.c2_end]]
    .map(([k, v]) => `<span class="pill ${v ? "info" : "idle"}">${esc(k)} · ${esc(v ? fmtDate(v) : "—")}</span>`).join(" ");
  const lad = (a.ladder || []).filter((s) => s.sent).map((s) => `Gelombang ${s.cohort}: ${num(s.returned || 0)} beli setelah pengingat · ${num(s.vouchers || 0)} voucher`);
  return card(`Uji aktif · ${a.experiment_id}`, `<div style="display:flex;flex-wrap:wrap;gap:6px">${steps}</div>
    ${stat("Kandidat", `${String(a.category || "").replace(/_/g, " ")}${a.discount_pct ? ` · ${num(a.discount_pct)}%` : ""}`)}
    ${stat("Desain", a.design || "—")}${stat("Penerima prioritas", num(a.n_target_s1 || 0))}${stat("Jendela ukur", `${num(a.post_days || 0)} hari`)}
    ${lad.map((t) => `<div class="small muted" style="margin-top:6px">${esc(t)}</div>`).join("")}`);
}

export function experiments(list) {
  if (!list.length) return card("Riwayat uji", none("Belum ada"));
  const sup = list.some((e) => e.evaluation?.supplier_sales);
  const sales = sup ? [{ label: "Penjualan SKU supplier", num: true, render: (e) => {
    const s = e.evaluation?.supplier_sales;
    return s ? `${esc(rpm(s.total))}<div class="small muted">${esc(ci(s.total_ci))}</div>` : "—";
  } }] : [];
  return card("Riwayat uji", table([...list].reverse(), [
    { label: "ID", render: (e) => `<b class="small">${esc(e.experiment_id)}</b><div class="small muted">${esc(fmtDate(e.registered_at))}</div>` },
    { label: "Kandidat", render: (e) => `<span class="small">${esc(String(e.category || "").replace(/_/g, " "))}${e.discount_pct ? ` · ${num(e.discount_pct)}%` : ""}</span>` },
    { label: "Model", render: (e) => `<span class="small">${e.ml_phase ? esc(PHASES[e.ml_phase]) : "—"}</span>` },
    { label: "Keputusan", render: (e) => (e.decision ? decisionPill(e.decision) : `<span class="pill info">Berjalan</span>`) },
    { label: "Efek / member", num: true, render: (e) => `${esc(rpm(e.est))}<div class="small muted">${esc(ci(e.ci))}</div>` },
    ...sales,
    { label: "Status", render: (e) => `<span class="small">${esc(e.status || "")}</span>` },
  ]));
}

export function candidates(c) {
  if (!c?.rows?.length) return "";
  const sup = c.rows.some((r) => r.n_skus != null);
  const supCols = sup ? [
    { label: "Supplier", render: (r) => `<span class="small">${esc(r.supplier || "—")}</span>` },
    { label: "SKU lolos margin", num: true, render: (r) => (r.n_skus != null ? `${num(r.n_skus_margin_ok || 0)} / ${num(r.n_skus)}` : "—") },
    { label: "Dana supplier", num: true, render: (r) => (r.funded_share != null ? pct(r.funded_share, 0) : "—") },
  ] : [];
  const short = sup ? c.rows.filter((r) => r.skus_below_floor).map((r) =>
    `<div class="small muted" style="margin-top:6px">${esc(r.category)} · kurang dana: ${esc(r.skus_below_floor)}</div>`).join("") : "";
  return card(`Kandidat · ${fmtDate(c.date)}`, table(c.rows, [
    { label: "Kandidat", render: (r) => `<span class="small">${esc([r.anchor, r.category].filter(Boolean).join(" → ").replace(/_/g, " "))}</span>` },
    ...supCols,
    { label: "Diskon", num: true, render: (r) => (r.discount_pct != null ? num(r.discount_pct) + "%" : "—") },
    { label: "Eligible", num: true, render: (r) => num(r.n_eligible || 0) },
    { label: "Efek", num: true, render: (r) => esc(rpm(r.plausible_effect)) },
    { label: "MDE", num: true, render: (r) => esc(rpm(r.MDE_theta_H)) },
    { label: "Rasio", num: true, render: (r) => (r.detectability_ratio != null ? num(r.detectability_ratio, 2) : "—") },
    { label: "Status", render: (r) => pill(r.status) },
  ]) + short);
}

export function groups(title, res) {
  const rows = Object.entries(res || {}).map(([k, v]) => ({ k, ...v })).sort((a, b) => b.total - a.total);
  if (!rows.length) return "";
  return card(title, table(rows, [
    { label: "Segmen", render: (r) => `<b class="small">${esc(segLabel(r.k))}</b>` },
    { label: "Voucher", num: true, render: (r) => num(r.n_treated) },
    { label: "Kontrol", num: true, render: (r) => num(r.n_control) },
    { label: "Margin / member", num: true, render: (r) => `${esc(rpm(r.est))}<div class="small muted">${esc(ci(r.ci))}</div>` },
    { label: "Total", num: true, render: (r) => `<b style="color:var(${r.total >= 0 ? "--pos" : "--neg"})">${esc(rpm(r.total))}</b>` },
    { label: "Status", render: (r) => `<span class="pill ${r.harmful ? "neg" : r.total > 0 ? "pos" : "idle"}">${r.harmful ? "Dikeluarkan" : r.total > 0 ? "Untung" : "Rugi"}</span>` },
  ]));
}

export function production(list) {
  if (!list.length) return "";
  return card("Kebijakan produksi", table(list, [
    { label: "ID", render: (p) => `<b class="small">${esc(p.experiment_id)}</b>` },
    { label: "Peran", render: (p) => `<span class="pill ${p.role === "juara" ? "pos" : "idle"}">${p.role === "juara" ? "Juara" : "Pensiun"}</span>` },
    { label: "Model", render: (p) => `<span class="small">${p.ml_phase ? esc(PHASES[p.ml_phase]) : "Aturan"}</span>` },
    { label: "Periode", render: (p) => `<span class="small">${esc(fmtDate(p.since))}${p.retired ? ` – ${esc(fmtDate(p.retired))}` : ""}</span>` },
    { label: "Efek / member", num: true, render: (p) => esc(rpm(p.est)) },
  ]));
}
