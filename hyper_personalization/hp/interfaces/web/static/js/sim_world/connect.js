import { esc } from "../core/dom.js";
import { insight, pageHead, table } from "../core/ui.js";

const PARTS = [
  ["Data transaksi, member, produk, stok", "Nyata · DBWH PEPITO", "Tetap sama", true],
  ["Delapan mesin aksi dan kebijakan kontak", "Nyata · kode produksi yang sama", "Tetap sama", true],
  ["Pengiriman penawaran ke member", "Rekaan · App tiruan", "App membership vendor menerima payload sesuai spesifikasi integrasi", false],
  ["Penawaran dilihat member", "Rekaan · waktu lihat mengikuti jadwal kirim", "Event viewed dari App", false],
  ["Opt-out dan komplain", "Rekaan · naik bila kontak terlalu sering", "Event opt-out dan komplain dari App", false],
  ["Respons member terhadap penawaran", "Rekaan · dikalibrasi dari histori promo", "Perilaku member yang sebenarnya, terbaca dari transaksi", false],
  ["Pemakaian voucher di kasir", "Rekaan · POS tiruan per promo_id", "Redeem POS dengan promo_id khusus eksperimen", false],
  ["Poin loyalty dan harga bundle", "Rekaan · buku poin dan aturan paket tiruan", "Sistem poin App dan aturan bundle di POS", false],
  ["Dana supplier", "Rekaan · porsi dana sesuai konfigurasi", "Data pendanaan dari sistem promosi", false],
  ["Evaluasi dan keputusan mesin", "Nyata · kode produksi yang sama", "Tetap sama", true],
];

export async function render(root, ctx) {
  const pr = ctx.world.projection;
  const promos = ctx.world.assumptions?.supplier_promos || [];
  const rows = [
    ...(pr ? [["Belanja member setelah data terakhir", "Proyeksi · pola belanja diputar ke depan", "Transaksi nyata setiap hari dari DBWH", false]] : []),
    ...(pr?.adoption ? [["Jumlah member App", `Rekaan · ${pr.adoption.factor}× member nyata`, "Member yang benar-benar memasang App", false]] : []),
    ...(promos.length ? [["Perjanjian dana supplier", `Rekaan · ${promos.length} promo`, "Promo supplier nyata dari tim merchandising", false]] : []),
    ...PARTS];
  root.innerHTML = `${pageHead("Apa yang berubah ketika mesin tersambung?", "Hanya sumber data di luar mesin yang diganti")}
    ${insight("Prinsip", ["Mesin tidak tahu dirinya sedang disimulasikan. Ia membaca data dan event melalui pintu yang sama dengan yang nanti dipakai App dan POS sungguhan.",
      "Ketika integrasi tersedia, bagian rekaan dilepas dan diganti sumber nyata. Keputusan, evaluasi, dan laporan tetap berjalan dengan cara yang sama seperti yang terlihat di Dunia Simulasi."])}
    <div class="mt">${table(rows, [
      { label: "Bagian", render: (r) => `<b>${esc(r[0])}</b>` },
      { label: "Di Dunia Simulasi", render: (r) => `<span class="pill ${r[3] ? "info" : "warn"}">${esc(r[1])}</span>` },
      { label: "Saat tersambung", render: (r) => esc(r[2]) },
    ])}</div>`;
}
