import { esc, fmtDate, num, pct, rpShort, title } from "../../core/dom.js";
import { openMarkdown } from "../../core/modal.js";
import { card, insight, kpi, pageHead, pill, table } from "../../core/ui.js";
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
  ["redeem_if_buying", "Pembeli rutin yang memakai voucher", (x) => pct(x, 0)],
  ["new_trip_share", "Pembelian tambahan berupa kunjungan baru", (x) => pct(x, 0)],
  ["pull_forward_share", "Pembelian yang hanya dimajukan", (x) => pct(x, 0)],
];
const PROGRAM_LABEL = { PRM: "Promosi personal (PRM)", WBK: "Win-back (WBK)" };
const EVENT_LABEL = { LAUNCH: "Eksperimen diluncurkan", LAUNCH_COHORT2: "Kohort 2 diluncurkan", DECISION: "Keputusan",
  PRODUCTION_ROLLOUT: "Rollout produksi", PRODUCTION_STOP: "Produksi dihentikan" };
const SIM_BANNER = `<div class="insight sim-banner"><div><div class="t">SIMULASI</div>
  <p>Transaksi member diambil dari data nyata. Respons member terhadap voucher direkayasa oleh model yang dikalibrasi dari promo historis. Tidak ada voucher yang dikirim ke member.</p></div></div>`;

function scenarioSwitch(scenarios, current) {
  return `<div class="seg" role="tablist">${Object.entries(scenarios).filter(([, s]) => s.aggregate?.n).map(([k, s]) =>
    `<button data-sc="${esc(k)}" class="${k === current ? "on" : ""}">${esc(s.label)}</button>`).join("")}</div>`;
}

function verdict(a, stress) {
  const m = a.strategies.mesin, mass = a.strategies.massal, tgt = a.strategies.target_tanpa_uji;
  const truth = a.true_theta_mean > 0 ? "menguntungkan" : "tidak menguntungkan";
  const scale = a.decisions.SCALE_UP_CONTROLLED || 0;
  return [`${stress ? "<b>Uji batas, bukan perkiraan:</b> semua member yang melihat voucher dan tadinya tidak akan membeli dianggap membeli. " : ""}Dalam skenario ini promosi yang dipilih sebenarnya <b>${truth}</b> (${esc(rpShort(a.true_theta_mean))} per member target). Mesin memutuskan scale-up pada <b>${pct(scale, 0)}</b> simulasi.`,
    `Sepanjang horizon, mesin menghasilkan <b>${esc(rpShort(m.mean))}</b>, dibanding promo massal ${esc(rpShort(mass.mean))} dan promo bertarget tanpa uji ${esc(rpShort(tgt.mean))}. Mesin sama atau lebih baik dari promo massal pada <b>${pct(a.machine_beats_mass, 0)}</b> pengulangan.`];
}

function scenarioBlock(sc) {
  const a = sc.aggregate, s = a.strategies;
  const rows = STRATEGIES.map(([key, short, label]) => ({ key, short, label, ...s[key] }));
  return `<div class="row cols-3 mt">
      ${kpi("Mesin sepanjang horizon", esc(rpShort(s.mesin.mean)), `rentang 90% ${esc(rpShort(s.mesin.p05))} s.d. ${esc(rpShort(s.mesin.p95))}`, "Kontribusi bersih tambahan rata-rata dari semua pengulangan dan titik mulai.", true)}
      ${kpi("Selisih dengan promo massal", esc(rpShort(s.mesin.mean - s.massal.mean)), `diskon keluar ${esc(rpShort(s.mesin.discount))} vs ${esc(rpShort(s.massal.discount))}`)}
      ${kpi("Peluang mesin rugi", pct(s.mesin.prob_loss, 0), `promo massal ${pct(s.massal.prob_loss, 0)}`, "Porsi pengulangan yang berakhir dengan kontribusi bersih negatif.")}
    </div>
    <div class="mt">${insight("Kesimpulan skenario", verdict(a, sc.params?.stress))}</div>
    <div class="mt">${card("Kontribusi bersih tambahan per strategi", strategyBars(rows, { label: sc.label }), { help: "Batang adalah rata-rata. Garis tipis adalah rentang 90% hasil simulasi. Arahkan kursor ke baris untuk detail.", sub: "horizon penuh" })}</div>`;
}

function accuracy(scenarios) {
  const rows = Object.values(scenarios).filter((s) => s.aggregate?.n).map((s) => ({ label: s.label, ...s.aggregate }));
  return table(rows, [
    { label: "Skenario", key: "label" },
    { label: "Efek sebenarnya", num: true, render: (r) => esc(rpShort(r.true_theta_mean)), help: "Rata-rata efek per member target menurut model simulasi." },
    { label: "Scale saat layak", num: true, render: (r) => pct(r.scale_when_worth, 0), help: "Porsi simulasi berefek minimal MDE yang diputuskan scale." },
    { label: "Scale saat merugikan", num: true, render: (r) => pct(r.scale_when_harmful, 1), help: "Porsi simulasi berefek nol atau negatif yang diputuskan scale. Harus mendekati nol." },
    { label: "Keputusan mesin", render: (r) => decisionBar(r.decisions) },
  ]) + decisionLegend();
}

function detection(rows) {
  if (!rows?.length) return `<div class="empty">Tidak ada titik mulai yang lolos rencana, jadi uji deteksi tidak dijalankan.</div>`;
  const zero = rows.map((d) => d.rows.find((r) => r.multiple === 0)?.scale ?? 0), one = rows.map((d) => d.rows.find((r) => r.multiple === 1)?.scale ?? 0);
  const avg = (v) => v.reduce((a, b) => a + b, 0) / v.length;
  return `<div class="row cols-2"><div>${detectionChart(rows)}</div><div>
    ${insight("Aturan keputusan mesin teruji di data nyata", [`Bila promosi tidak berefek, mesin keliru memutuskan scale pada <b>${pct(avg(zero), 1)}</b> pengulangan (rencana 2,5%).`,
      `Bila efeknya sebesar MDE, mesin menangkapnya pada <b>${pct(avg(one), 0)}</b> pengulangan (rencana 80%).`])}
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
    { label: "Gate batas atas", help: "Batas atas efek voucher dibanding MDE. Ditolak berarti mesin dengan gate ini tidak meluncurkan voucher tersebut.", render: (s) => (s.gate ? pill(s.gate.pass ? "PASS" : "FAIL", `${s.gate.pass ? "Lolos" : "Ditolak"} · ${num(s.gate.upper_bound_ratio, 2)}× MDE`) : "—") },
    { label: "Keterangan", render: (s) => esc(s.status === "GO" ? (s.covers_stage2 ? "dua tahap" : "tahap 1 saja") : (s.reasons || []).join("; ")) },
  ]);
}

function gateNote(r) {
  const gates = r.starts.filter((s) => s.status === "GO" && s.gate).map((s) => s.gate);
  if (!gates.length) return "";
  const blocked = gates.filter((g) => !g.pass), alt = [...new Set(blocked.map((g) => g.alternative).filter(Boolean))];
  const lines = [`Pada <b>${blocked.length} dari ${gates.length}</b> titik mulai, batas atas voucher yang dipilih di bawah MDE, sehingga mesin dengan gate ini tidak meluncurkannya sama sekali dan biaya uji menjadi nol.`];
  if (alt.length) lines.push(`Pada sebagian titik itu mesin akan beralih ke kandidat lain yang masih mungkin terbukti: ${alt.map((a) => esc(title(a))).join(", ")}.`);
  lines.push("Hasil strategi tetap menguji voucher tersebut, untuk menunjukkan bahwa aturan keputusan sekuensial juga menghentikannya bila tetap diluncurkan.");
  return `<div class="mt">${insight("Gate batas atas di perencana", lines)}</div>`;
}

function assumptions(scenarios) {
  const list = Object.values(scenarios);
  return `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Asumsi</th>${list.map((s) => `<th class="num">${esc(s.label)}</th>`).join("")}</tr></thead>
    <tbody>${PARAMS.map(([k, label, f]) => `<tr><td>${esc(label)}</td>${list.map((s) => `<td class="num">${esc(k === "slope_multiplier" && s.params.max_conversion ? "semua terdorong" : f(s.params[k]))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

function upperBound(r) {
  const sc = Object.values(r.scenarios).find((s) => s.params.max_conversion && s.aggregate?.n);
  const mdes = (r.detection || []).flatMap((d) => d.rows.filter((x) => x.multiple === 1).map((x) => x.effect_rp));
  if (!sc || !mdes.length) return "";
  const mde = mdes.reduce((a, b) => a + b, 0) / mdes.length, top = sc.aggregate.true_theta_mean;
  const lines = [`Bila setiap member yang melihat voucher dan tadinya tidak akan membeli ternyata membeli, efek per member target hanya <b>${esc(rpShort(top))}</b>. Efek terkecil yang dapat dibuktikan eksperimen (MDE) rata-rata <b>${esc(rpShort(mde))}</b>, jadi batas atas ini <b>${pct(top / mde, 0)}</b> dari MDE.`];
  if (top < mde) lines.push("Voucher dengan nilai seperti ini tidak dapat terbukti menguntungkan lewat eksperimen, berapa pun respons member, sehingga mesin selalu berhenti. Bila efek sebenarnya mendekati skenario dasar, berhenti mencegah kerugian. Bila mendekati batas atas, berhenti melewatkan keuntungan kecil yang tidak dapat dibuktikan. Untuk membedakan keduanya dengan bukti, penawarannya yang perlu diperkuat (nilai voucher, cakupan kategori, atau jumlah penerima), bukan aturan keputusan mesin.");
  return `<div class="mt">${insight("Batas atas efek voucher", lines)}</div>`;
}

const PROGRAM_NOTE = {
  PRM: "Voucher diskon kategori untuk member aktif yang sudah melewati siklus beli kategorinya.",
  WBK: "Voucher belanja semua kategori untuk member yang mulai menjauh. Pembanding memakai populasi yang sama: promo massal ke semua member yang mulai menjauh, promo acak, dan target mesin tanpa uji.",
};

function programSwitch(p, current) {
  if (!p.result?.winback) return "";
  return `<div class="seg" role="tablist">${["PRM", "WBK"].map((k) =>
    `<button data-prog="${k}" class="${k === current ? "on" : ""}">${esc(PROGRAM_LABEL[k])}</button>`).join("")}</div>`;
}

function proofSection(p, prog = "PRM") {
  if (!p.available) {
    return card("Laporan pembuktian", `<div class="empty">Belum ada laporan pembuktian di <code>${esc(p.dir)}</code>.<br>
      Jalankan <code>uv run hp sim-proof --assume-app-consent</code> di server mesin. Laporan dicadangkan ke PostgreSQL dan muncul di sini.</div>`);
  }
  const r = prog === "WBK" ? p.result.winback : p.result, names = Object.keys(r.scenarios).filter((k) => r.scenarios[k].aggregate?.n);
  const head = `${programSwitch(p, prog)}${p.result.winback ? `<p class="small muted">${esc(PROGRAM_NOTE[prog])}</p>` : ""}`;
  if (!names.length) return head + card("Laporan pembuktian", `<div class="empty">Tidak ada titik mulai yang lolos rencana mesin. Lihat tabel titik mulai.</div>`) + `<div class="mt">${card("Titik mulai yang diuji", starts(r.starts))}</div>`;
  const current = names.includes("dasar") ? "dasar" : names[0];
  return `${head}<div class="card"><div class="card-h"><h3>Apakah mesin lebih baik dari cara promosi lain?</h3>
      <span class="sub">data s.d. ${esc(fmtDate(r.data_through))} · ${num(r.seeds)} pengulangan · horizon ${num(r.horizon_days)} hari</span>
      <span style="flex:1"></span>${p.report ? `<button class="btn" id="report">Laporan lengkap</button>` : ""}</div>
      ${scenarioSwitch(r.scenarios, current)}<div id="scenario">${scenarioBlock(r.scenarios[current])}</div>${upperBound(r)}${gateNote(r)}</div>
    <div class="mt">${card("Ketepatan keputusan mesin", accuracy(r.scenarios), { help: "Layak scale: efek sebenarnya minimal MDE. Merugikan: efek sebenarnya nol atau negatif.", sub: "semua skenario" })}</div>
    <div class="mt">${card("Uji deteksi pada data nyata", detection(r.detection), { help: "Kelompok penerima diacak ulang pada transaksi nyata, lalu efek yang besarnya diketahui ditambahkan.", sub: "tanpa model respons" })}</div>
    <div class="mt">${card("Titik mulai yang diuji", starts(r.starts))}</div>
    <div class="mt">${card("Asumsi per skenario", assumptions(r.scenarios), { sub: "config/simulation.json" })}</div>`;
}

function dailySection(d) {
  if (!d.available) {
    return card("Run harian mode simulasi", `<div class="empty">Belum ada run harian simulasi di <code>${esc(d.dir)}</code>.<br>
      Jalankan <code>uv run hp daily --assume-app-consent --simulate dasar</code> di server mesin.</div>`);
  }
  const rows = d.rows || [], last = rows[rows.length - 1] || {};
  const programs = d.programs?.length ? d.programs : [{ code: "PRM", status: d.status, last_step: d.last_step, active: d.active, production: d.production }];
  const line = (p) => {
    const act = p.active ? `eksperimen aktif <b>${esc(p.active.experiment_id)}</b> · kohort 1 ${esc(fmtDate(p.active.t0_c1))} – ${esc(fmtDate(p.active.c1_end))}` : "tidak ada eksperimen aktif";
    const prod = p.production.length ? ` · produksi: ${p.production.map((x) => `${esc(title(x.category))} sejak ${esc(fmtDate(x.since))}`).join(", ")}` : "";
    return `<div><b>${esc(PROGRAM_LABEL[p.code] || p.code)}</b>: status <b>${esc(p.status || "—")}</b>, langkah terakhir ${esc(fmtDate(p.last_step))}, ${act}${prod}.</div>`;
  };
  return `<div class="small muted">${last.scenario ? `<div>Skenario simulasi <b>${esc(last.scenario)}</b>.</div>` : ""}${programs.map(line).join("")}</div>
    <div class="row cols-3 mt">
      ${kpi("Voucher diterbitkan", num(last.vouchers), `${num(last.delivered)} terkirim · ${num(last.viewed)} dilihat`)}
      ${kpi("Pembelian tambahan", num(last.incremental), `${num(last.subsidized)} voucher jadi subsidi`, "Tambahan: member yang tidak membeli di data nyata tetapi terdorong voucher. Subsidi: pembeli rutin yang memakai voucher.")}
      ${kpi("Kontribusi bersih tambahan", esc(rpShort(last.contribution_delta_rp)), `diskon keluar ${esc(rpShort(last.discount_rp))}`, "Sampai hari ini, setelah diskon dan pembelian yang hanya dimajukan.", true)}
    </div>
    ${rows.length > 1 ? `<div class="mt">${card("Perkembangan kumulatif", cumulativeChart(rows), { sub: `${num(rows.length)} hari run` })}</div>` : ""}
    <div class="mt">
      ${card("Per eksperimen", (last.experiments || []).length ? table(last.experiments, [
        { label: "Eksperimen", key: "experiment_id" }, { label: "Kategori", render: (e) => esc(title(e.category)) },
        { label: "Mulai", render: (e) => esc(fmtDate(e.valid_from)) }, { label: "Voucher", num: true, render: (e) => num(e.vouchers) },
        { label: "Tambahan", num: true, render: (e) => num(e.incremental) }, { label: "Subsidi", num: true, render: (e) => num(e.subsidized) },
        { label: "Kontribusi", num: true, render: (e) => esc(rpShort(e.contribution_delta_rp)) }]) : `<div class="empty">Belum ada voucher yang berlaku.</div>`)}
      ${card("Keputusan mesin", d.events.length ? `<div class="timeline">${d.events.slice().reverse().map((e) => `<div class="ev"><div class="d">${esc(fmtDate(e.date))}</div><div class="pt"></div>
        <div>${e.program ? `<span class="pill plain idle">${esc(e.program)}</span> ` : ""}<b>${esc(EVENT_LABEL[e.event] || e.event)}</b>${e.decision ? " " + pill(e.decision) : ""}<div class="small muted">${esc([e.experiment_id, e.category && title(e.category), e.reason].filter(Boolean).join(" · "))}</div></div></div>`).join("")}</div>`
        : `<div class="empty">Belum ada keputusan.</div>`, { sub: "dari status mesin simulasi", cls: "mt" })}
    </div>`;
}

export async function render(root, ctx) {
  const v = await ctx.store.get("proof");
  root.innerHTML = `${pageHead("Apakah mesin terbukti berguna sebelum kampanye nyata?", "Bukti dari simulasi di atas data transaksi nyata")}
    ${SIM_BANNER}
    <div class="page-q mt2">Laporan pembuktian</div><div class="mt" id="proofsec"></div>
    <div class="page-q mt2">Run harian mode simulasi</div><div class="mt">${dailySection(v.daily)}</div>`;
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
