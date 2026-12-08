import { api, esc } from "../core/dom.js";
import { errorBox, loader } from "../core/ui.js";

const PROMO = {
  store: async () => (await import("./promotion/index.js")).store,
  tabs: { ringkasan: () => import("./promotion/overview.js"), kandidat: () => import("./promotion/categories.js"),
    audiens: () => import("./promotion/audience.js"), riwayat: () => import("./promotion/history.js"),
    eksekusi: () => import("./promotion/decision.js"), data: () => import("./promotion/data.js"),
    governance: () => import("./promotion/simulation.js"), pemantauan: () => import("./promotion/assurance.js"),
    nilai: () => import("./promotion/ledger.js"),
    bukti: () => import("./promotion/proof.js") },
};
const WINBACK = {
  store: async () => (await import("./winback/index.js")).store,
  tabs: { ringkasan: () => import("./winback/overview.js"), audiens: () => import("./winback/audience.js"),
    kandidat: () => import("./winback/candidates.js"), riwayat: () => import("./promotion/history.js") },
};
const program = (id) => ({
  store: async () => (await import("./program/index.js")).storeFor(id),
  tabs: { ringkasan: () => import("./program/overview.js"), audiens: () => import("./program/audience.js"),
    kandidat: () => import("./program/candidates.js"), riwayat: () => import("./promotion/history.js") },
});

export const ALIAS = { kategori: "kandidat", diskon: "kandidat", simulasi: "governance", keputusan: "eksekusi" };

function spec(id) {
  return id === "promotion" ? PROMO : id === "winback" ? WINBACK : program(id);
}

export function supports(meta, sub) {
  return Boolean(meta.live && spec(meta.id).tabs[sub]);
}

export async function render(root, ctx, meta, sub, base) {
  const s = spec(meta.id);
  const st = await api(`/api/engines/${meta.id}/status`).catch((e) => ({ state: "error", message: e.message }));
  if (st.state === "error") { root.innerHTML = errorBox(st.message); return; }
  if (st.state !== "ready" && sub !== "riwayat") {
    root.innerHTML = `<div class="card" style="max-width:560px;margin:30px auto"><div class="card-h"><h3>Menyiapkan data</h3></div>
      <p class="small muted" style="margin:0"><span class="spin" style="display:inline-block;vertical-align:-4px;margin-right:8px"></span>${esc(st.message || "Memuat transaksi")}</p></div>`;
    const here = location.hash;
    setTimeout(() => { if (location.hash === here) render(root, ctx, meta, sub, base); }, 3000);
    return;
  }
  root.innerHTML = loader("Memuat");
  try {
    const mod = await s.tabs[sub]();
    await mod.render(root, { ...ctx, meta, store: await s.store(), base });
  } catch (e) {
    root.innerHTML = errorBox(e);
  }
}
