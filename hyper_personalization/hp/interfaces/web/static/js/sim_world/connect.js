import { esc } from "../core/dom.js";
import { icon } from "../core/icons.js";

const PARTS = [
  ["Data transaksi, member, produk, stok", "Nyata · DBWH PEPITO", "Sama", true],
  ["Mesin aksi dan kebijakan kontak", "Nyata · kode produksi", "Sama", true],
  ["Pengiriman penawaran ke member", "Simulasi · App tiruan", "App membership vendor menerima payload sesuai spesifikasi integrasi", false],
  ["Penawaran dilihat member", "Simulasi · waktu lihat mengikuti jadwal kirim", "Event viewed dari App", false],
  ["Opt-out dan komplain", "Simulasi · naik bila kontak terlalu sering", "Event opt-out dan komplain dari App", false],
  ["Respons member terhadap penawaran", "Simulasi · dikalibrasi dari histori promo", "Perilaku member yang sebenarnya, terbaca dari transaksi", false],
  ["Pemakaian voucher di kasir", "Simulasi · POS tiruan per promo_id", "Redeem POS dengan promo_id khusus eksperimen", false],
  ["Poin loyalty dan harga bundle", "Simulasi · buku poin dan aturan paket tiruan", "Sistem poin App dan aturan bundle di POS", false],
  ["Dana supplier", "Simulasi · porsi dana sesuai konfigurasi", "Data pendanaan dari sistem promosi", false],
  ["Evaluasi dan keputusan mesin", "Nyata · kode produksi", "Sama", true],
];

function item(r, i) {
  const [kind, ...rest] = r[1].split(" · ");
  return `<li style="--i:${i}"><span class="st ${r[3] ? "real" : "sim"}"></span><b>${esc(r[0])}</b>
    <div class="now"><span class="k">${esc(kind)}</span>${esc(rest.join(" · "))}</div>
    <span class="to" aria-hidden="true">${icon("arrow")}</span><div class="prod">${r[2] === "Sama" ? `<span class="same">Sama dengan sekarang</span>` : esc(r[2])}</div></li>`;
}

export async function render(root, ctx) {
  const pr = ctx.world.projection;
  const promos = ctx.world.assumptions?.supplier_promos || [];
  const rows = [
    ...(pr ? [["Belanja member setelah data terakhir", "Proyeksi · pola belanja diputar ke depan", "Transaksi nyata setiap hari dari DBWH", false]] : []),
    ...(pr?.adoption ? [["Jumlah member App", `Simulasi · ${pr.adoption.factor}× member nyata`, "Member yang benar-benar memasang App", false]] : []),
    ...(promos.length ? [["Perjanjian dana supplier", `Simulasi · ${promos.length} promo`, "Promo supplier nyata dari tim merchandising", false]] : []),
    ...PARTS];
  const real = rows.filter((r) => r[3]), sim = rows.filter((r) => !r[3]);
  const head = `<div class="rk-int-h"><span>Komponen</span><span>Sekarang</span><span></span><span>Saat produksi</span></div>`;
  root.innerHTML = `<div class="card rk-int-sum"><div><span class="lab">Sudah nyata</span><b>${real.length} <small>dari ${rows.length} komponen</small></b></div>
      <div class="rk-int-bar" aria-hidden="true">${[...real, ...sim].map((r) => `<i class="${r[3] ? "real" : "sim"}"></i>`).join("")}</div>
      <div class="rk-legend"><span><i class="real"></i>Nyata · data dan kode produksi</span><span><i class="sim"></i>Disimulasikan · diganti App, POS, dan data saat live</span></div></div>
    <div class="card mt"><div class="card-h"><h3>Disimulasikan</h3><span class="sub">${sim.length} komponen</span></div>${head}<ul class="rk-int">${sim.map(item).join("")}</ul></div>
    <div class="card mt"><div class="card-h"><h3>Sudah nyata</h3><span class="sub">${real.length} komponen</span></div>${head}<ul class="rk-int">${real.map(item).join("")}</ul></div>`;
}
