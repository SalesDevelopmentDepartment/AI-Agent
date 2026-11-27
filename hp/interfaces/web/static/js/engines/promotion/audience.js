import { esc, num, pct, title } from "../../core/dom.js";
import { insight, kpi, pageHead, tip } from "../../core/ui.js";
import { gainCurve } from "../../core/charts.js";

export async function render(root, ctx) {
  const o = await ctx.store.get("overview");
  const top = o.funnel[0].count || 1;
  const eligible = o.funnel.find((x) => x.step === "Eligible")?.count || 0;
  const target = o.funnel.find((x) => x.step.startsWith("Terpilih"))?.count || 0;
  const drops = o.funnel.filter((x) => x.count < 0).sort((a, b) => a.count - b.count);
  const rows = o.funnel.map((x) => {
    const drop = x.count < 0, v = Math.abs(x.count);
    const name = x.step.replace("Gugur: ", "");
    return `<div class="fr ${drop ? "drop" : ""}"><div class="nm">${drop ? "− " : ""}${esc(name)}</div>
      <div class="bar"><i style="width:${Math.max(0.6, (100 * v) / top)}%"></i></div><div class="v">${drop ? "−" : ""}${num(v)}</div></div>`;
  }).join("");
  const q = o.targeting.score_quantiles || [];
  root.innerHTML = `${pageHead("Siapa yang dapat dan layak menerima penawaran?", "Dari seluruh member yang terjangkau sampai kelompok target eksperimen")}
    <div class="row cols-3">
      ${kpi("Terjangkau kanal", num(top), "member app aktif", "Saat ini kanal promosi adalah aplikasi. Member tanpa app belum dapat menerima voucher.")}
      ${kpi("Memenuhi syarat", num(eligible), pct(eligible / top, 0) + " dari yang terjangkau", "", true)}
      ${kpi("Target eksperimen", num(target), pct(o.targeting.top_share, 0) + " skor tertinggi", "", true)}
    </div>
    <div class="card mt"><div class="card-h"><h3>Corong audiens</h3>${tip("Aturan dicek berurutan. Setiap member gugur di aturan pertama yang tidak terpenuhi, sehingga jumlahnya selalu konsisten.")}
      <span class="sub">contoh kategori: ${esc(title(o.reference_category))}</span></div><div class="funnel">${rows}</div></div>
    <div class="row cols-2 mt">
      <div class="card"><div class="card-h"><h3>Bagaimana target dipilih</h3>${tip("Targeting adalah hipotesis yang diuji eksperimen, bukan bukti. Eksperimen membandingkan target dengan non-target untuk mengetahui apakah pemilihan ini memang lebih baik dari acak.")}</div>
        <div class="row cols-2" style="gap:12px">
          <div><div class="small muted">Afinitas</div><div style="font-weight:600">Porsi belanja kategori 12 bulan</div><div class="small muted">Seberapa relevan kategori bagi member.</div></div>
          <div><div class="small muted">Waktu</div><div style="font-weight:600">Hari sejak beli ÷ interval biasa</div><div class="small muted">Sudah lewat jadwal, tetapi belum terlalu lama.</div></div>
        </div>
        <div class="mt">${gainCurve()}</div>
        <div class="small muted">Bobot waktu menurut rasio keterlambatan. Member yang belum jatuh tempo kemungkinan membeli sendiri tanpa voucher; yang terlalu lama kemungkinan sudah pindah.</div></div>
      <div class="card"><div class="card-h"><h3>Skor targeting</h3></div>
        <div class="row cols-3" style="gap:10px">${kpi("Median", num(q[0], 3))}${kpi("Persentil 80", num(q[1], 3))}${kpi("Persentil 95", num(q[2], 3))}</div>
        <div class="formula mt">skor = afinitas × bobot waktu
target (S=1) = ${pct(o.targeting.top_share, 0)} skor tertinggi
jendela pengukuran = 14 hari promo + ${num(o.targeting.derived_post_days)} hari sesudahnya</div>
        <p class="small muted">Versi kebijakan <code>${esc(o.targeting.policy_version)}</code> dikunci sebelum eksperimen, sehingga tidak dapat diubah berdasarkan hasil.</p></div>
    </div>
    <div class="mt">${insight("Insight audiens", [`${num(top)} member dapat dijangkau, ${num(eligible)} memenuhi syarat, dan ${num(target)} dipilih sebagai target.`
      + (drops.length ? ` Penyusutan terbesar berasal dari <b>${esc(drops[0].step.replace("Gugur: ", "").toLowerCase())}</b> (${num(-drops[0].count)} member).` : "")],
      ["Ukuran audiens menentukan seberapa kecil efek yang dapat dibuktikan. Menambah kanal di luar app adalah cara paling langsung untuk memperbesar populasi."])}</div>`;
}
