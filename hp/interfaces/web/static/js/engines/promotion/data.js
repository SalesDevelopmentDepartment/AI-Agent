import { esc, fmtDate, num, pct, rpShort } from "../../core/dom.js";
import { card, insight, kpi, pageHead, pill } from "../../core/ui.js";
import { flowDiagram } from "../../core/charts.js";

function gauge(label, value, limit, higherIsBetter, help) {
  const ok = higherIsBetter ? value >= limit : value <= limit;
  const scale = Math.max(limit * 1.6, value, 0.0001);
  return `<div class="card"><div class="card-h"><h3>${esc(label)}</h3>${pill(ok ? "PASS" : "FAIL", ok ? "Lolos" : "Gagal")}</div>
    <div style="font:650 30px var(--font-display);font-variant-numeric:tabular-nums">${pct(value, value < 0.01 ? 3 : 1)}</div>
    <div class="meter mt" style="height:8px"><i style="width:${Math.min(100, (100 * value) / scale)}%;background:${ok ? "var(--pos)" : "var(--neg)"}"></i><b style="left:${(100 * limit) / scale}%"></b></div>
    <div class="small muted mt">Batas governance ${higherIsBetter ? "minimal" : "maksimal"} ${pct(limit, 0)} · ${help}</div></div>`;
}

export async function render(root, ctx) {
  const o = await ctx.store.get("overview");
  const d = o.data, q = o.quality, g = o.gates;
  const lineage = [
    { name: "core.fact_sales", desc: `${num(q.n_lines_all_customers_365d)} line 12 bulan (semua pelanggan)`, tone: "pos", help: "Replika transaksi POS harian di PostgreSQL PEPI_AI." },
    { name: "Identity map", desc: "nomor kartu, atau nomor HP yang dinormalisasi", tone: "pos", help: "Sekitar 40% kode kartu di transaksi sebenarnya nomor HP. Tanpa pemetaan ini, ratusan ribu transaksi tidak terhubung ke member." },
    { name: "dim_member", desc: `${num(d.members)} member app aktif`, tone: "pos", help: "Master member dari sistem loyalty, disinkronkan harian dari DBWH." },
    { name: "Produk & stok", desc: `${num(d.skus)} SKU · ${num(d.stores)} toko`, tone: "pos", help: "Kategori = departemen di core.dim_item. Ketersediaan dari stok harian." },
    { name: "Kontribusi", desc: "net value − WAC", tone: "pos", help: "Diskon sudah termasuk dalam net value; tidak dihitung dua kali." },
  ];
  root.innerHTML = `${pageHead("Apakah data cukup layak untuk mengambil keputusan?", "Sumber data, kualitas, dan gate yang menjaga mesin dari keputusan berbasis data yang lemah")}
    <div class="row cols-6">
      ${kpi("Transaksi member", num(d.lines), `${esc(fmtDate(d.first_date))} – ${esc(fmtDate(d.last_date))}`)}
      ${kpi("Member", num(d.members), q.population === "synthetic" ? "data sintetis" : "app aktif")}
      ${kpi("SKU", num(d.skus))}${kpi("Toko", num(d.stores))}
      ${kpi("Net sales", rpShort(d.net_sales), "populasi member")}${kpi("Margin kontribusi", pct(d.margin), rpShort(d.contribution))}
    </div>
    <div class="card mt"><div class="card-h"><h3>Alur data menuju mesin</h3><span class="sub">semua dibaca dari database internal, tanpa layanan eksternal</span></div>${flowDiagram(lineage)}</div>
    <div class="row cols-2 mt">
      ${gauge("Sales terhubung ke member", g.identity_share_sales, g.min_identity, true, "personalisasi hanya relevan untuk penjualan yang dapat dikaitkan ke member")}
      ${gauge("COGS yang diimputasi", g.cogs_imputed || 0, g.max_cogs_imputed, false, "kontribusi tidak dapat dipercaya tanpa biaya pokok yang valid")}
    </div>
    <div class="row cols-2 mt">
      ${card("Pembersihan otomatis", `<table class="tbl"><tr><td>Line duplikat dibuang</td><td class="num">${num(q.n_duplicate_lines_removed)}</td></tr>
        <tr><td>Line dengan SKU tidak dikenal</td><td class="num">${pct(q.share_lines_unknown_sku, 2)}</td></tr>
        <tr><td>COGS yang tidak dapat dipulihkan</td><td class="num">${pct(q.share_lines_cogs_unresolved, 2)}</td></tr></table>`)}
      ${card("Consent penawaran", `<p style="margin:0 0 10px">${q.assume_app_consent ? pill("warn", "Diasumsikan") : pill("PASS", "Dari master member")}</p>
        <p class="small muted" style="margin:0">${q.assume_app_consent ? "Sumber consent belum tersedia. Analisis ini memperlakukan aktivasi app sebagai persetujuan menerima penawaran in-app. Ketentuan ini perlu dikonfirmasi tim legal sebelum ada voucher yang dikirim." : "Consent dibaca langsung dari kolom marketing_consent."}</p>`)}
    </div>
    <div class="mt">${insight("Kesimpulan kualitas data", [g.failures.length ? `Mesin berhenti di tahap ini: ${esc(g.failures.join("; "))}.`
      : `Data lolos semua gate. ${pct(g.identity_share_sales, 0)} penjualan terhubung ke member dan biaya pokok tersedia untuk hampir seluruh transaksi, sehingga kontribusi bersih dapat diukur dengan andal.`])}</div>`;
}
