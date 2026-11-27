import { esc, fmtDate, num, pct, rp, rpShort, title } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { insight, pageHead, pill, table, tip } from "../../core/ui.js";
import { chosen, headline, requiredLift } from "./narrative.js";

const RULES = [
  ["Guardrail dilanggar (stok, opt-out, keluhan)", "SUSPEND", "Eksperimen dihentikan; kategori dikeluarkan"],
  ["Dampak positif terbukti dan melewati hurdle", "SCALE_UP_CONTROLLED", "Masuk produksi dengan 10% holdout permanen"],
  ["Dampak positif terbukti tetapi di bawah hurdle", "REDESIGN_BELOW_HURDLE", "Coba level diskon atau kategori lain"],
  ["Dampak negatif terbukti", "STOP_NEGATIVE", "Kategori dikeluarkan"],
  ["Tidak ada dampak berarti (efek berarti dapat disingkirkan)", "STOP_NEGLIGIBLE", "Kategori dikeluarkan"],
  ["Bukti belum cukup", "UNDERPOWERED", "Eksperimen baru yang terpisah (maks sesuai governance)"],
];

async function latestPack(store) {
  const eng = await store.get("engine");
  const run = (eng.runs || []).find((r) => r.name.endsWith("_plan"));
  if (!run) return null;
  const d = await store.run(run.name);
  const f = (n) => (d.files || []).find((x) => x.name === n);
  return { name: run.name, fin: f("finance__exposure.json")?.content, stock: f("store_ops__stock_plan.csv"),
    pay: f("app_team__offer_payload_RESTRICTED.csv"), bia: f("app_team__buy_it_again_RESTRICTED.csv") };
}

function team(ic, who, what, detail) {
  return `<div class="tm"><div class="ic">${icon(ic)}</div><b>${esc(who)}</b><div>${what}</div>${detail ? `<div class="small muted mt">${detail}</div>` : ""}</div>`;
}

export async function render(root, ctx) {
  const [p, pack] = await Promise.all([ctx.store.get("plan"), latestPack(ctx.store)]);
  const b = p.baseline, c = chosen(b) || {}, a = b.analysis || {}, h = headline(b);
  const go = b.status === "GO";
  const tight = (pack?.stock?.preview || []).filter((r) => r.required_cover_vs_baseline > 1.5).map((r) => r.store_id);
  root.innerHTML = `${pageHead("Apa yang diputuskan, mengapa, dan bagaimana hasilnya akan dinilai?", h.title)}
    <div class="row cols-2">
      <div class="card"><div class="card-h"><h3>Memo keputusan</h3>${pill(b.status)}</div>
        <div class="memo">
          <div>Keputusan</div><div>${go ? `Uji diskon <b>${c.discount_pct}%</b> untuk <b>${esc(title(b.category))}</b>, maksimal ${b.offer.max_units_per_voucher} unit per voucher, sekali pakai.` : "Tahan. Tidak ada voucher yang dikirim."}</div>
          <div>Alasan</div><div>${go ? `Rasio kelayakan tertinggi (${num(c.detectability_ratio, 2)}). Diskon ${c.discount_pct}% adalah level terkecil yang menjaga margin setelah diskon ${pct(c.margin_after_discount)}.` : esc((b.reasons || []).join("; "))}</div>
          <div>Desain</div><div>${go ? `${esc(c.design)}: ${pct(b.design_row["P(Z=1|S=1)"], 0)} target dan ${pct(b.design_row["P(Z=1|S=0)"], 0)} non-target menerima voucher; sisanya pembanding acak.` : "—"}</div>
          <div>Batas risiko</div><div>${go ? `Eksposur diskon maksimum ${rp(c.vouchers * (b.face_value_max || 0))} per cohort. Guardrail stok, opt-out, dan keluhan dipantau harian.` : "Tidak ada eksposur."}</div>
          <div>Syarat berhasil</div><div>${go ? `Promo harus menambah kontribusi bersih minimal ${rp(a.min_effect_of_interest)} per member target (≈ ${pct(requiredLift(c), 0)} kontribusi kategori) agar terbukti.` : "—"}</div>
          <div>Jadwal</div><div>${go ? `Jendela ${num(b.outcome_days)} hari. Evaluasi interim otomatis${pack?.fin ? " pada " + esc(fmtDate(pack.fin.evaluation_date)) : ""}.` : "Mesin memeriksa ulang otomatis."}</div>
        </div></div>
      <div class="card"><div class="card-h"><h3>Parameter penilaian yang diturunkan mesin</h3>${tip("Tidak ada parameter yang diisi manual. Semua diturunkan dari data dan governance, lalu dikunci sebelum eksperimen dimulai.")}</div>
        ${go ? table([
          { k: "Hurdle kontribusi bersih", v: rp(a.hurdle_per_account), s: "governance · 0 berarti break-even" },
          { k: "Efek minimum yang berarti", v: rp(a.min_effect_of_interest), s: "= efek terdeteksi rencana" },
          { k: "Target presisi (½ lebar CI)", v: rp(a.target_ci_halfwidth), s: "SE rencana × z × toleransi" },
          { k: "Batas winsor (analisis sensitivitas)", v: rpShort(a.winsor_cap), s: "persentil 99 historis" },
          { k: "Signifikansi", v: `α ${num(a.alpha, 2)} · ${num(a.n_stages)} tahap`, s: "batas O'Brien-Fleming" },
        ], [{ label: "Parameter", key: "k" }, { label: "Nilai", num: true, key: "v" }, { label: "Asal", render: (r) => `<span class="small muted">${esc(r.s)}</span>` }]) : '<div class="empty">Tidak ada eksperimen yang direncanakan.</div>'}</div>
    </div>
    <div class="card mt"><div class="card-h"><h3>Paket tindakan per tim</h3>${tip("Instruksi yang ditulis mesin. Dalam mode shadow belum ada yang dikirim; file yang berisi ID member hanya dapat dibaca sistem eksekusi.")}
      <span class="sub">${pack ? "dari " + esc(pack.name) : "belum ada paket"}</span></div>
      ${go ? `<div class="team">
        ${team("phone", "App team", `Tayangkan <b>${num(pack?.pay?.rows ?? c.vouchers)}</b> voucher dan Buy It Again untuk semua member eksperimen.`, "Catat assigned, delivered, viewed, redeemed.")}
        ${team("store", "Store Ops", `Siapkan stok ${esc(title(b.category))} di ${num(pack?.stock?.rows)} toko.`, tight.length ? `Kebutuhan > 1,5× normal: toko ${esc(tight.join(", "))}` : "Tidak ada toko yang butuh stok jauh di atas normal.")}
        ${team("wallet", "Finance", `Eksposur maksimum <b>${rpShort(pack?.fin?.max_discount_liability_rp)}</b>.`, pack?.fin ? `Voucher berlaku ${esc(fmtDate(pack.fin.voucher_valid[0]))} – ${esc(fmtDate(pack.fin.voucher_valid[1]))}` : "")}
        ${team("brief", "Manajemen & CRM", "Tidak mengirim promo kategori yang sama lewat kanal lain ke member eksperimen.", "Menjaga pembanding tetap bersih.")}
      </div>` : '<div class="empty">Tidak ada tindakan untuk tim.</div>'}</div>
    <div class="card mt"><div class="card-h"><h3>Bagaimana mesin memutuskan setelah eksperimen</h3>${tip("Aturan dikunci sebelum eksperimen dimulai, sehingga hasil tidak dapat ditafsirkan sesuai kepentingan.")}</div>
      ${table(RULES.map(([k, s, t]) => ({ k, s, t })), [{ label: "Hasil eksperimen", key: "k" }, { label: "Keputusan", render: (r) => pill(r.s, r.s.replaceAll("_", " ").toLowerCase()) }, { label: "Tindakan mesin", key: "t" }])}</div>
    ${go ? `<div class="mt">${insight("Catatan untuk manajemen", ["Keputusan ini dibuat dalam mode shadow: mesin sudah menyiapkan semua instruksi, tetapi tidak ada voucher yang dikirim sampai consent penawaran dikonfirmasi dan integrasi App siap."])}</div>` : ""}`;
}
