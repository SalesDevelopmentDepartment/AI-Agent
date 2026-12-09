import { esc, fmtDate, num, pct, rpShort, title } from "../../core/dom.js";
import { openMarkdown } from "../../core/modal.js";
import { card, kpi, pill, table } from "../../core/ui.js";
import { cumulativeChart, decisionBar, decisionLegend, detectionChart, strategyBars } from "./proof_charts.js";

const STRATEGIES = [
  ["mesin", "Mesin", "Mesin: uji dulu, scale bila terbukti, stop bila tidak"],
  ["target_tanpa_uji", "Bertarget tanpa uji", "Promo ke target mesin langsung, tanpa eksperimen"],
  ["acak", "Promo acak", "Promo ke member acak, jumlah sama dengan target mesin"],
  ["massal", "Promo massal", "Promo ke semua member eligible setiap siklus"],
  ["tanpa_promo", "Tanpa promo", "Tidak ada voucher"],
];
const PARAMS = [
  ["slope_multiplier", "Pengali respons hasil kalibrasi", (x) => `${num(x, 1)}×`],
  ["view_rate", "Member yang melihat voucher", (x) => pct(x, 0)],
  ["pos_view_rate", "Member tanpa app yang melihat voucher kasir", (x) => pct(x, 0)],
  ["redeem_if_buying", "Pembeli rutin yang memakai voucher", (x) => pct(x, 0)],
  ["new_trip_share", "Pembelian tambahan berupa kunjungan baru", (x) => pct(x, 0)],
  ["pull_forward_share", "Pembelian yang hanya dimajukan", (x) => pct(x, 0)],
];
const PROGRAM_LABEL = { PRM: "Promosi personal (PRM)", WBK: "Win-back (WBK)" };
const EVENT_LABEL = { LAUNCH: "Eksperimen diluncurkan", LAUNCH_COHORT2: "Kohort 2 diluncurkan", DECISION: "Keputusan",
  PRODUCTION_ROLLOUT: "Rollout produksi", PRODUCTION_STOP: "Produksi dihentikan" };
const SIM_BANNER = `<div class="sim-note"><b>SIMULASI</b> · transaksi nyata · respons member dikalibrasi dari promo historis</div>`;
const note = (head, lines) => `<div class="sim-note"><b>${esc(head)}</b><br>${lines.join("<br>")}</div>`;

function scenarioSwitch(scenarios, current) {
  return `<div class="seg" role="tablist">${Object.entries(scenarios).filter(([, s]) => s.aggregate?.n).map(([k, s]) =>
    `<button data-sc="${esc(k)}" class="${k === current ? "on" : ""}">${esc(s.label)}</button>`).join("")}</div>`;
}

function verdict(a, stress) {
  const m = a.strategies.mesin, mass = a.strategies.massal, tgt = a.strategies.target_tanpa_uji;
  const truth = a.true_theta_mean > 0 ? "menguntungkan" : "tidak menguntungkan";
  const scale = a.decisions.SCALE_UP_CONTROLLED || 0;
  return [`${stress ? "<b>Uji batas</b> · " : ""}Efek aktual <b>${esc(rpShort(a.true_theta_mean))}</b>/member (${truth}) · scale <b>${pct(scale, 0)}</b>`,
    `Mesin <b>${esc(rpShort(m.mean))}</b> · massal ${esc(rpShort(mass.mean))} · tanpa uji ${esc(rpShort(tgt.mean))} · unggul atas massal <b>${pct(a.machine_beats_mass, 0)}</b>`];
}

function scenarioBlock(sc) {
  const a = sc.aggregate, s = a.strategies;
  const rows = STRATEGIES.map(([key, short, label]) => ({ key, short, label, ...s[key] }));
  return `<div class="row cols-3 mt">
      ${kpi("Mesin", esc(rpShort(s.mesin.mean)), `P5–P95 ${esc(rpShort(s.mesin.p05))} – ${esc(rpShort(s.mesin.p95))}`, "", true)}
      ${kpi("Selisih vs massal", esc(rpShort(s.mesin.mean - s.massal.mean)), `diskon ${esc(rpShort(s.mesin.discount))} vs ${esc(rpShort(s.massal.discount))}`)}
      ${kpi("Peluang rugi", pct(s.mesin.prob_loss, 0), `massal ${pct(s.massal.prob_loss, 0)}`)}
    </div>
    <div class="mt">${note("Ringkasan", verdict(a, sc.params?.stress))}</div>
    <div class="mt">${card("Margin bersih per strategi", strategyBars(rows, { label: sc.label }), { sub: "horizon penuh" })}</div>`;
}

function accuracy(scenarios) {
  const rows = Object.values(scenarios).filter((s) => s.aggregate?.n).map((s) => ({ label: s.label, ...s.aggregate }));
  return table(rows, [
    { label: "Skenario", key: "label" },
    { label: "Efek aktual", num: true, render: (r) => esc(rpShort(r.true_theta_mean)) },
    { label: "Scale saat layak", num: true, render: (r) => pct(r.scale_when_worth, 0) },
    { label: "Scale saat rugi", num: true, render: (r) => pct(r.scale_when_harmful, 1) },
    { label: "Keputusan", render: (r) => decisionBar(r.decisions) },
  ]) + decisionLegend();
}

function detection(rows) {
  if (!rows?.length) return `<div class="empty">Belum ada data</div>`;
  const zero = rows.map((d) => d.rows.find((r) => r.multiple === 0)?.scale ?? 0), one = rows.map((d) => d.rows.find((r) => r.multiple === 1)?.scale ?? 0);
  const avg = (v) => v.reduce((a, b) => a + b, 0) / v.length;
  return `<div class="row cols-2"><div>${detectionChart(rows)}</div><div>
    ${note("Uji deteksi", [`Efek nol → salah scale <b>${pct(avg(zero), 1)}</b> (target 2,5%)`, `Efek = MDE → terdeteksi <b>${pct(avg(one), 0)}</b> (target 80%)`])}
    ${table(rows.flatMap((d) => d.rows.map((r) => ({ ...r, t0: d.t0, category: d.category }))), [
      { label: "Mulai", render: (r) => esc(fmtDate(r.t0)) }, { label: "Kategori", render: (r) => esc(title(r.category)) },
      { label: "Efek", render: (r) => (r.multiple === 0 ? "nol" : `${num(r.multiple, 1)}× MDE`) },
      { label: "Scale", num: true, render: (r) => pct(r.scale, 0) }, { label: "Stop", num: true, render: (r) => pct(r.stop, 0) }])}</div></div>`;
}

function starts(list) {
  return table(list, [
    { label: "Mulai", render: (s) => esc(fmtDate(s.t0)) },
    { label: "Keputusan rencana", render: (s) => pill(s.status) },
    { label: "Kategori", render: (s) => esc(s.category ? title(s.category) : "—") },
    { label: "Diskon", num: true, render: (s) => (s.discount_pct ? `${s.discount_pct}%` : "—") },
    { label: "Eligible", num: true, render: (s) => num(s.n_eligible) },
    { label: "Target", num: true, render: (s) => num(s.n_target) },
    { label: "Gate batas atas", render: (s) => (s.gate ? pill(s.gate.pass ? "PASS" : "FAIL", `${s.gate.pass ? "Lolos" : "Ditolak"} · ${num(s.gate.upper_bound_ratio, 2)}× MDE`) : "—") },
    { label: "Keterangan", render: (s) => esc(s.status === "GO" ? (s.covers_stage2 ? "dua tahap" : "tahap 1 saja") : (s.reasons || []).join("; ")) },
  ]);
}

function gateNote(r) {
  const gates = r.starts.filter((s) => s.status === "GO" && s.gate).map((s) => s.gate);
  if (!gates.length) return "";
  const blocked = gates.filter((g) => !g.pass), alt = [...new Set(blocked.map((g) => g.alternative).filter(Boolean))];
  const lines = [`Ditolak gate: <b>${blocked.length} dari ${gates.length}</b> titik mulai`];
  if (alt.length) lines.push(`Kandidat alternatif: ${alt.map((a) => esc(title(a))).join(", ")}`);
  return `<div class="mt">${note("Gate batas atas", lines)}</div>`;
}

function assumptions(scenarios) {
  const list = Object.values(scenarios);
  return `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Asumsi</th>${list.map((s) => `<th class="num">${esc(s.label)}</th>`).join("")}</tr></thead>
    <tbody>${PARAMS.filter(([k]) => list.every((s) => s.params[k] !== undefined)).map(([k, label, f]) => `<tr><td>${esc(label)}</td>${list.map((s) => `<td class="num">${esc(k === "slope_multiplier" && s.params.max_conversion ? "semua terdorong" : f(s.params[k]))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

function upperBound(r) {
  const sc = Object.values(r.scenarios).find((s) => s.params.max_conversion && s.aggregate?.n);
  const mdes = (r.detection || []).flatMap((d) => d.rows.filter((x) => x.multiple === 1).map((x) => x.effect_rp));
  if (!sc || !mdes.length) return "";
  const mde = mdes.reduce((a, b) => a + b, 0) / mdes.length, top = sc.aggregate.true_theta_mean;
  const lines = [`Batas atas <b>${esc(rpShort(top))}</b>/member · MDE <b>${esc(rpShort(mde))}</b> · ${pct(top / mde, 0)} dari MDE`];
  if (top < mde) lines.push("Di bawah MDE: penawaran perlu diperkuat (nilai voucher, cakupan, atau jumlah penerima)");
  return `<div class="mt">${note("Batas atas efek", lines)}</div>`;
}

const PROGRAM_NOTE = {
  PRM: "Voucher diskon untuk member aktif yang melewati siklus beli",
  WBK: "Voucher belanja untuk member yang mulai menjauh",
};

function programSwitch(p, current) {
  if (!p.result?.winback) return "";
  return `<div class="seg" role="tablist">${["PRM", "WBK"].map((k) =>
    `<button data-prog="${k}" class="${k === current ? "on" : ""}">${esc(PROGRAM_LABEL[k])}</button>`).join("")}</div>`;
}

function proofSection(p, prog = "PRM") {
  if (!p.available) {
    return card("Laporan pembuktian", `<div class="empty">Belum ada data<br><code>uv run hp sim-proof --assume-app-consent</code></div>`);
  }
  const r = prog === "WBK" ? p.result.winback : p.result, names = Object.keys(r.scenarios).filter((k) => r.scenarios[k].aggregate?.n);
  const head = `${programSwitch(p, prog)}${p.result.winback ? `<p class="small muted">${esc(PROGRAM_NOTE[prog])}</p>` : ""}`;
  if (!names.length) return head + card("Laporan pembuktian", `<div class="empty">Tidak ada titik mulai yang lolos</div>`) + `<div class="mt">${card("Titik mulai", starts(r.starts))}</div>`;
  const current = names.includes("dasar") ? "dasar" : names[0];
  return `${head}<div class="card"><div class="card-h"><h3>Perbandingan strategi</h3>
      <span class="sub">data s.d. ${esc(fmtDate(r.data_through))} · ${num(r.seeds)} pengulangan · horizon ${num(r.horizon_days)} hari</span>
      <span style="flex:1"></span>${p.report ? `<button class="btn" id="report">Laporan lengkap</button>` : ""}</div>
      ${scenarioSwitch(r.scenarios, current)}<div id="scenario">${scenarioBlock(r.scenarios[current])}</div>${upperBound(r)}${gateNote(r)}</div>
    <div class="mt">${card("Ketepatan keputusan", accuracy(r.scenarios), { sub: "semua skenario" })}</div>
    <div class="mt">${card("Uji deteksi · data nyata", detection(r.detection), { sub: "tanpa model respons" })}</div>
    <div class="mt">${card("Titik mulai", starts(r.starts))}</div>
    <div class="mt">${card("Asumsi per skenario", assumptions(r.scenarios), { sub: "config/simulation.json" })}</div>`;
}

function dailySection(d) {
  if (!d.available) {
    return card("Run harian simulasi", `<div class="empty">Belum ada data<br><code>uv run hp daily --assume-app-consent --simulate dasar</code></div>`);
  }
  const rows = d.rows || [], last = rows[rows.length - 1] || {};
  const programs = d.programs?.length ? d.programs : [{ code: "PRM", status: d.status, last_step: d.last_step, active: d.active, production: d.production }];
  const line = (p) => {
    const act = p.active ? `uji <b>${esc(p.active.experiment_id)}</b> · ${esc(fmtDate(p.active.t0_c1))} – ${esc(fmtDate(p.active.c1_end))}` : "tidak ada uji aktif";
    const prod = p.production.length ? ` · produksi: ${p.production.map((x) => `${esc(title(x.category))} sejak ${esc(fmtDate(x.since))}`).join(", ")}` : "";
    return `<div><b>${esc(PROGRAM_LABEL[p.code] || p.code)}</b> · ${esc(p.status || "—")} · ${esc(fmtDate(p.last_step))} · ${act}${prod}</div>`;
  };
  return `<div class="small muted">${last.scenario ? `<div>Skenario <b>${esc(last.scenario)}</b></div>` : ""}${programs.map(line).join("")}</div>
    <div class="row cols-3 mt">
      ${kpi("Voucher", num(last.vouchers), `${num(last.delivered)} terkirim · ${num(last.viewed)} dilihat`)}
      ${kpi("Inkremental", num(last.incremental), `${num(last.subsidized)} non-inkremental`)}
      ${kpi("Margin bersih", esc(rpShort(last.contribution_delta_rp)), `diskon ${esc(rpShort(last.discount_rp))}`, "", true)}
    </div>
    ${rows.length > 1 ? `<div class="mt">${card("Perkembangan kumulatif", cumulativeChart(rows), { sub: `${num(rows.length)} hari run` })}</div>` : ""}
    <div class="mt">
      ${card("Per uji", (last.experiments || []).length ? table(last.experiments, [
        { label: "Uji", key: "experiment_id" }, { label: "Kategori", render: (e) => esc(title(e.category)) },
        { label: "Mulai", render: (e) => esc(fmtDate(e.valid_from)) }, { label: "Voucher", num: true, render: (e) => num(e.vouchers) },
        { label: "Inkremental", num: true, render: (e) => num(e.incremental) }, { label: "Non-inkremental", num: true, render: (e) => num(e.subsidized) },
        { label: "Margin bersih", num: true, render: (e) => esc(rpShort(e.contribution_delta_rp)) }]) : `<div class="empty">Belum ada</div>`)}
      ${card("Log aktivitas", d.events.length ? `<div class="timeline">${d.events.slice().reverse().map((e) => `<div class="ev"><div class="d">${esc(fmtDate(e.date))}</div><div class="pt"></div>
        <div>${e.program ? `<span class="pill plain idle">${esc(e.program)}</span> ` : ""}<b>${esc(EVENT_LABEL[e.event] || e.event)}</b>${e.decision ? " " + pill(e.decision) : ""}<div class="small muted">${esc([e.experiment_id, e.category && title(e.category), e.reason].filter(Boolean).join(" · "))}</div></div></div>`).join("")}</div>`
        : `<div class="empty">Belum ada</div>`, { cls: "mt" })}
    </div>`;
}

export async function render(root, ctx) {
  const v = await ctx.store.get("proof");
  root.innerHTML = `${SIM_BANNER}
    <div class="page-q mt2">Laporan pembuktian</div><div class="mt" id="proofsec"></div>
    <div class="page-q mt2">Run harian simulasi</div><div class="mt">${dailySection(v.daily)}</div>`;
  const sec = root.querySelector("#proofsec");
  const show = (prog) => {
    sec.innerHTML = proofSection(v.proof, prog);
    const r = prog === "WBK" ? v.proof.result?.winback : v.proof.result;
    sec.querySelectorAll("[data-prog]").forEach((b) => b.addEventListener("click", () => show(b.dataset.prog)));
    sec.querySelectorAll("[data-sc]").forEach((b) => b.addEventListener("click", () => {
      sec.querySelectorAll("[data-sc]").forEach((x) => x.classList.toggle("on", x === b));
      sec.querySelector("#scenario").innerHTML = scenarioBlock(r.scenarios[b.dataset.sc]);
    }));
    const rep = sec.querySelector("#report");
    if (rep) rep.onclick = () => openMarkdown("Laporan pembuktian simulasi", v.proof.report);
  };
  show("PRM");
}
