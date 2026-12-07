import { esc, fmtDate, num, pct, rp, rpShort, title } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { pill, table } from "../../core/ui.js";
import { chosen, requiredLift } from "./narrative.js";

const RULES = [
  ["Guardrail dilanggar", "SUSPEND", "Ditangguhkan", "Uji dihentikan · kandidat dikeluarkan"],
  ["Efek positif ≥ hurdle", "SCALE_UP_CONTROLLED", "Diperluas", "Produksi · holdout permanen"],
  ["Efek positif < hurdle", "REDESIGN_BELOW_HURDLE", "Rancang ulang", "Diskon atau kandidat lain"],
  ["Efek negatif", "STOP_NEGATIVE", "Merugi", "Kandidat dikeluarkan"],
  ["Efek tidak signifikan", "STOP_NEGLIGIBLE", "Tidak signifikan", "Kandidat dikeluarkan"],
  ["Data kurang", "UNDERPOWERED", "Data kurang", "Uji baru · maks sesuai governance"],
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
  const b = p.baseline, c = chosen(b) || {}, a = b.analysis || {};
  const go = b.status === "GO";
  const tight = (pack?.stock?.preview || []).filter((r) => r.required_cover_vs_baseline > 1.5).map((r) => r.store_id);
  root.innerHTML = `
    <div class="row cols-2">
      <div class="card"><div class="card-h"><h3>Keputusan</h3>${pill(b.status)}</div>
        <div class="memo">
          <div>Penawaran</div><div>${go ? `${esc(title(b.category))} · diskon ${c.discount_pct}% · maks ${b.offer.max_units_per_voucher} unit · sekali pakai` : "Tahan"}</div>
          <div>Alasan</div><div>${go ? `Rasio ${num(c.detectability_ratio, 2)} · margin setelah diskon ${pct(c.margin_after_discount)}` : esc((b.reasons || []).join("; "))}</div>
          <div>Desain</div><div>${go ? `${esc(c.design)} · target ${pct(b.design_row["P(Z=1|S=1)"], 0)} · non-target ${pct(b.design_row["P(Z=1|S=0)"], 0)}` : "—"}</div>
          <div>Eksposur maks.</div><div>${go ? `${rp(c.vouchers * (b.face_value_max || 0))} per gelombang` : "Rp0"}</div>
          <div>Efek minimum</div><div>${go ? `${rp(a.min_effect_of_interest)} per member · kenaikan ${pct(requiredLift(c), 0)}` : "—"}</div>
          <div>Jadwal</div><div>${go ? `${num(b.outcome_days)} hari${pack?.fin ? ` · evaluasi ${esc(fmtDate(pack.fin.evaluation_date))}` : ""}` : "—"}</div>
        </div></div>
      <div class="card"><div class="card-h"><h3>Parameter evaluasi</h3></div>
        ${go ? table([
          { k: "Hurdle", v: rp(a.hurdle_per_account), s: "governance" },
          { k: "Efek minimum", v: rp(a.min_effect_of_interest), s: "MDE rencana" },
          { k: "Presisi (½ CI)", v: rp(a.target_ci_halfwidth), s: "SE × z × toleransi" },
          { k: "Winsor", v: rpShort(a.winsor_cap), s: "P99 historis" },
          { k: "Signifikansi", v: `α ${num(a.alpha, 2)} · ${num(a.n_stages)} tahap`, s: "O'Brien-Fleming" },
        ], [{ label: "Parameter", key: "k" }, { label: "Nilai", num: true, key: "v" }, { label: "Asal", render: (r) => `<span class="small muted">${esc(r.s)}</span>` }]) : '<div class="empty">Belum ada</div>'}</div>
    </div>
    <div class="card mt"><div class="card-h"><h3>Paket tindakan</h3>
      <span class="sub">${pack ? esc(pack.name) : "—"}</span></div>
      ${go ? `<div class="team">
        ${team("phone", "App", `<b>${num(pack?.pay?.rows ?? c.vouchers)}</b> voucher + Buy It Again`, "Event: assigned, delivered, viewed, redeemed")}
        ${team("store", "Store Ops", `Stok ${esc(title(b.category))} · ${num(pack?.stock?.rows)} toko`, tight.length ? `> 1,5× normal: ${esc(tight.join(", "))}` : "")}
        ${team("wallet", "Finance", `Eksposur maks. <b>${rpShort(pack?.fin?.max_discount_liability_rp)}</b>`, pack?.fin ? `${esc(fmtDate(pack.fin.voucher_valid[0]))} – ${esc(fmtDate(pack.fin.voucher_valid[1]))}` : "")}
        ${team("brief", "CRM", "Tanpa promo kategori yang sama ke member uji", "")}
      </div>` : '<div class="empty">Belum ada</div>'}</div>
    <div class="card mt"><div class="card-h"><h3>Aturan keputusan</h3></div>
      ${table(RULES.map(([k, s, l, t]) => ({ k, s, l, t })), [{ label: "Hasil", key: "k" }, { label: "Keputusan", render: (r) => pill(r.s, r.l) }, { label: "Tindakan", key: "t" }])}</div>`;
}
