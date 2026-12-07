import { esc, fmtDate, num, pct, rpShort } from "../../core/dom.js";
import { card, kpi, pill } from "../../core/ui.js";
import { flowDiagram } from "../../core/charts.js";

function gauge(label, value, limit, higherIsBetter) {
  const ok = higherIsBetter ? value >= limit : value <= limit;
  const scale = Math.max(limit * 1.6, value, 0.0001);
  return `<div class="card"><div class="card-h"><h3>${esc(label)}</h3>${pill(ok ? "PASS" : "FAIL", ok ? "Lolos" : "Gagal")}</div>
    <div style="font:650 30px var(--font-display);font-variant-numeric:tabular-nums">${pct(value, value < 0.01 ? 3 : 1)}</div>
    <div class="meter mt" style="height:8px"><i style="width:${Math.min(100, (100 * value) / scale)}%;background:${ok ? "var(--pos)" : "var(--neg)"}"></i><b style="left:${(100 * limit) / scale}%"></b></div>
    <div class="small muted mt">Batas ${higherIsBetter ? "min." : "maks."} ${pct(limit, 0)}</div></div>`;
}

export async function render(root, ctx) {
  const o = await ctx.store.get("overview");
  const d = o.data, q = o.quality, g = o.gates;
  const lineage = [
    { name: "core.fact_sales", desc: `${num(q.n_lines_all_customers_365d)} line · 12 bulan`, tone: "pos" },
    { name: "Identity map", desc: "kartu · nomor HP", tone: "pos" },
    { name: "dim_member", desc: `${num(d.members)} member App`, tone: "pos" },
    { name: "Produk & stok", desc: `${num(d.skus)} SKU · ${num(d.stores)} toko`, tone: "pos" },
    { name: "Kontribusi", desc: "net value − WAC", tone: "pos" },
  ];
  root.innerHTML = `
    <div class="row cols-6">
      ${kpi("Transaksi member", num(d.lines), `${esc(fmtDate(d.first_date))} – ${esc(fmtDate(d.last_date))}`)}
      ${kpi("Member", num(d.members), q.population === "synthetic" ? "sintetis" : "App")}
      ${kpi("SKU", num(d.skus))}${kpi("Toko", num(d.stores))}
      ${kpi("Net sales", rpShort(d.net_sales))}${kpi("Margin", pct(d.margin), rpShort(d.contribution))}
    </div>
    <div class="card mt"><div class="card-h"><h3>Lineage</h3></div>${flowDiagram(lineage)}</div>
    <div class="row cols-2 mt">
      ${gauge("Sales terhubung member", g.identity_share_sales, g.min_identity, true)}
      ${gauge("COGS diimputasi", g.cogs_imputed || 0, g.max_cogs_imputed, false)}
    </div>
    <div class="row cols-2 mt">
      ${card("Pembersihan", `<table class="tbl"><tr><td>Line duplikat</td><td class="num">${num(q.n_duplicate_lines_removed)}</td></tr>
        <tr><td>SKU tidak dikenal</td><td class="num">${pct(q.share_lines_unknown_sku, 2)}</td></tr>
        <tr><td>COGS tidak terpulihkan</td><td class="num">${pct(q.share_lines_cogs_unresolved, 2)}</td></tr></table>`)}
      ${card("Consent penawaran", `<p style="margin:0 0 10px">${q.assume_app_consent ? pill("warn", "Diasumsikan dari aktivasi App") : pill("PASS", "marketing_consent")}</p>
        <p class="small muted" style="margin:0">${q.assume_app_consent ? "Menunggu konfirmasi legal" : ""}</p>`)}
    </div>
    ${g.failures.length ? `<div class="err mt">Gate gagal: ${esc(g.failures.join("; "))}</div>` : ""}`;
}
