import { esc } from "../core/dom.js";
import { table } from "../core/ui.js";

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

export async function render(root, ctx) {
  const pr = ctx.world.projection;
  const promos = ctx.world.assumptions?.supplier_promos || [];
  const rows = [
    ...(pr ? [["Belanja member setelah data terakhir", "Proyeksi · pola belanja diputar ke depan", "Transaksi nyata setiap hari dari DBWH", false]] : []),
    ...(pr?.adoption ? [["Jumlah member App", `Simulasi · ${pr.adoption.factor}× member nyata`, "Member yang benar-benar memasang App", false]] : []),
    ...(promos.length ? [["Perjanjian dana supplier", `Simulasi · ${promos.length} promo`, "Promo supplier nyata dari tim merchandising", false]] : []),
    ...PARTS];
  root.innerHTML = `<h2 class="page-title">Integrasi</h2>
    <div>${table(rows, [
      { label: "Komponen", render: (r) => `<b>${esc(r[0])}</b>` },
      { label: "Simulasi", render: (r) => `<span class="pill ${r[3] ? "info" : "warn"}">${esc(r[1])}</span>` },
      { label: "Produksi", render: (r) => esc(r[2]) },
    ])}</div>`;
}
