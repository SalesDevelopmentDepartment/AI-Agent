import { esc, fmtDate, num, pct, rp, rpShort, title } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { insight, kpi, pill, tip } from "../../core/ui.js";
import { flowDiagram, sensitivityChart } from "../../core/charts.js";
import { chosen, evaluated, headline, passed, requiredLift, sensitivity, sensitivityNarrative } from "./narrative.js";

export async function render(root, ctx) {
  const [o, p, g] = await Promise.all([ctx.store.get("overview"), ctx.store.get("plan"), ctx.store.get("governance")]);
  const b = p.baseline, gov = g.values, c = chosen(b) || {};
  const cands = b.candidates || [], ev = evaluated(cands), ok = passed(cands);
  const f = Object.fromEntries(o.funnel.map((x) => [x.step, x.count]));
  const eligible = f.Eligible, target = o.funnel.find((x) => x.step.startsWith("Terpilih"))?.count;
  const h = headline(b);
  const sens = sensitivity(cands, gov.min_plausible_effect_to_mde);
  const exposure = (c.vouchers || 0) * (b.face_value_max || 0);
  const nodes = [
    { name: "Data", value: num(o.data.lines), desc: `transaksi · ${fmtDate(o.data.first_date)} – ${fmtDate(o.data.last_date)}`, tone: o.gates.failures.length ? "neg" : "pos", go: "data",
      help: "Transaksi member dari <b>core.fact_sales</b>, dipetakan ke identitas member lewat nomor kartu atau nomor HP." },
    { name: "Audiens", value: num(eligible), desc: `dari ${num(o.data.members)} member app aktif`, tone: eligible ? "pos" : "neg", go: "audiens",
      help: "Member yang dapat dijangkau kanal app dan cukup aktif berbelanja (minimal 4 kunjungan setahun, aktif 60 hari terakhir)." },
    { name: "Targeting", value: num(target), desc: `${pct(o.targeting.top_share, 0)} skor tertinggi`, tone: "pos", go: "audiens",
      help: "Member dengan afinitas tinggi terhadap kategori yang sudah melewati siklus beli biasanya. Mereka relevan, tetapi belum tentu membeli tanpa dorongan." },
    { name: "Kategori", value: `${ev.length}`, desc: "departemen dihitung", tone: ev.length ? "pos" : "neg", go: "kategori",
      help: "Untuk setiap departemen dihitung margin, level diskon yang aman, dan seberapa berisik belanja member secara historis." },
    { name: "Uji kelayakan", value: `${ok.length} lolos`, desc: "efek realistis ≥ efek terdeteksi", tone: ok.length ? "pos" : "neg", go: "kategori",
      help: "Eksperimen hanya dijalankan jika efek promo yang wajar diharapkan cukup besar untuk dibuktikan secara statistik." },
    { name: "Keputusan", value: b.status === "GO" ? esc(title(b.category)) : "Tahan", desc: b.status === "GO" ? `diskon ${c.discount_pct}% · ${esc(c.design || "")}` : "tidak ada kategori layak",
      tone: b.status === "GO" ? "pos" : "neg", go: "keputusan", help: "Kategori dengan rasio kelayakan tertinggi dipilih, beserta level diskon terkecil yang menjaga margin." },
    { name: "Eksekusi", value: b.status === "GO" ? num(c.vouchers) : "—", desc: b.status === "GO" ? "voucher · paket per tim" : "tidak ada", tone: b.status === "GO" ? "warn" : "idle", go: "keputusan",
      help: "Instruksi untuk App, Store Ops, Finance, dan manajemen. Dalam mode shadow belum ada yang dikirim." },
    { name: "Evaluasi", value: b.status === "GO" ? `${num(b.outcome_days)} hari` : "—", desc: "lalu scale up / ubah / stop", tone: "idle", go: "keputusan",
      help: "Setelah jendela promo dan periode sesudahnya, mesin membandingkan penerima dan pembanding lalu memutuskan sendiri berdasarkan aturan yang dikunci sebelumnya." },
  ];
  root.innerHTML = `
    <div class="hero"><div class="eyebrow">Rekomendasi mesin · data per ${esc(fmtDate(o.as_of))}</div>
      <h2>${h.title}</h2><p>${h.text}</p>
      <div class="verdict">${pill(b.status)}<b>${b.status === "GO" ? "Siap diuji dalam eksperimen terkontrol" : "Tidak ada voucher yang dikirim"}</b></div>
      <div class="reasons">
        <div><b>${ok.length} dari ${ev.length}</b>departemen lolos uji kelayakan dengan governance saat ini</div>
        <div><b>${b.status === "GO" ? pct(requiredLift(c), 0) : "—"}</b>kenaikan kontribusi ${b.status === "GO" ? esc(title(b.category)) : "kategori"} yang harus dicapai agar dampaknya terbukti</div>
        <div><b>${b.status === "GO" ? rpShort(exposure) : "Rp0"}</b>eksposur diskon maksimum per cohort, jika semua voucher ditukar penuh</div>
      </div></div>
    <div class="row cols-6 mt2">
      ${kpi("Member app aktif", num(o.data.members), "populasi kanal", "Kanal promosi saat ini adalah aplikasi; hanya member yang mengaktifkan app yang dapat menerima voucher.")}
      ${kpi("Memenuhi syarat", num(eligible), pct(eligible / o.data.members, 0) + " dari populasi", "Cukup sering berbelanja dan aktif dalam 60 hari terakhir.")}
      ${kpi("Target", num(target), "skor targeting tertinggi")}
      ${kpi("Efek terdeteksi (MDE)", b.status === "GO" ? rp(c.MDE_theta_H) : "—", "per member target", "Efek terkecil yang dapat dibuktikan eksperimen dengan peluang 80%.", true)}
      ${kpi("Efek realistis", b.status === "GO" ? rp(c.plausible_effect) : "—", `asumsi kenaikan ${pct(gov.assumed_max_category_lift, 0)}`, "Kontribusi kategori per member target dikali asumsi kenaikan dari governance.", true)}
      ${kpi("Sales terhubung member", pct(o.gates.identity_share_sales), "gate kualitas data", "Porsi penjualan yang dapat dikaitkan ke member tertentu.")}
    </div>
    <div class="card mt"><div class="card-h"><h3>Alur keputusan mesin</h3>${tip("Setiap tahap dijalankan berurutan. Warna menunjukkan hasil tahap: hijau lolos, merah menghentikan mesin, kuning menunggu eksekusi. Klik tahap untuk melihat rinciannya.")}
      <div class="legend" style="margin-left:auto"><span><i style="background:var(--pos)"></i>lolos</span><span><i style="background:var(--neg)"></i>berhenti</span><span><i style="background:var(--warn)"></i>menunggu</span><span><i style="background:var(--idle)"></i>belum terjadi</span></div></div>
      ${flowDiagram(nodes)}</div>
    <div class="row cols-2 mt">
      <div class="card"><div class="card-h"><h3>Seberapa kuat keputusan ini?</h3>${tip("Jumlah kategori yang lolos uji kelayakan pada berbagai asumsi kenaikan. Garis hitam adalah asumsi governance saat ini; garis emas adalah titik di mana keputusan berubah.")}</div>
        ${sensitivityChart(sens.points, gov.assumed_max_category_lift, sens.breakeven, { currentLabel: "saat ini", thresholdLabel: "titik balik", xLabel: "asumsi kenaikan kontribusi kategori" })}
        <div class="mt">${insight("Sensitivitas", [sensitivityNarrative(b, gov)])}</div></div>
      <div class="card"><div class="card-h"><h3>Yang menunggu keputusan manajemen</h3>${tip("Hal-hal yang tidak diputuskan mesin karena merupakan batas kebijakan atau ketentuan legal.")}</div>
        <div class="stack">
          ${decisionItem("sliders", "Asumsi kenaikan realistis", `Saat ini ${pct(gov.assumed_max_category_lift, 0)}. Menentukan seberapa optimistis mesin menilai dampak promo; nilai ini paling menentukan keputusan.`, "simulasi")}
          ${decisionItem("lock", "Consent penawaran in-app", "Aktivasi app saat ini dianggap sebagai persetujuan menerima penawaran. Perlu konfirmasi legal sebelum eksekusi.", "data")}
          ${decisionItem("users", "Perluasan kanal", `${num(o.data.members)} member terjangkau lewat app. Kanal tambahan (misalnya struk digital) memperbesar populasi dan mempertajam kemampuan membuktikan dampak.`, "audiens")}
        </div></div>
    </div>`;
  root.querySelectorAll(".flow .node").forEach((n) => n.addEventListener("click", () => ctx.go(ctx.base + n.dataset.go)));
  root.querySelectorAll("[data-goto]").forEach((n) => n.addEventListener("click", () => ctx.go(ctx.base + n.dataset.goto)));
}

function decisionItem(ic, head, text, target) {
  return `<div class="choice" style="display:flex;gap:12px;padding:14px;border-radius:16px;cursor:pointer;box-shadow:var(--raise-sm)" data-goto="${target}">
    <div style="width:34px;height:34px;border-radius:12px;box-shadow:var(--inset-sm);color:var(--gold-ink);display:grid;place-items:center;flex-shrink:0"><span style="width:17px;height:17px;display:block">${icon(ic)}</span></div>
    <div style="flex:1"><b>${esc(head)}</b><div class="small muted">${text}</div></div><span style="color:var(--ink-4);width:16px;height:16px;align-self:center">${icon("chevron")}</span></div>`;
}
