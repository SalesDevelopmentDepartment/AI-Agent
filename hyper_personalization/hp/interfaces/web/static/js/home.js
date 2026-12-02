import { api, esc, num, title } from "./core/dom.js";
import { tip } from "./core/ui.js";
import { flowDiagram } from "./core/charts.js";
import { coverage, filters, layerMap, liveCard, roadmap } from "./home_parts.js";
import { activityCard } from "./team.js";
import { bindDocs, docButton } from "./core/modal.js";

const LOOP = [
  { name: "Data", desc: "Transaksi, member, produk, stok dari database internal", help: "Setiap mesin membaca sumber yang sama dan menolak berjalan jika kualitas data di bawah batas governance." },
  { name: "Kandidat", desc: "Aksi yang mungkin dan siapa yang relevan", help: "Mesin menyusun semua kemungkinan tindakan beserta populasi yang memenuhi syarat." },
  { name: "Uji kelayakan", desc: "Apakah dampaknya bisa dibuktikan", help: "Sebelum bertindak, mesin memastikan eksperimen cukup sensitif untuk melihat efek yang realistis." },
  { name: "Eksperimen", desc: "Penerima vs pembanding, diacak", help: "Tindakan diberikan ke kelompok acak; kelompok lain menjadi pembanding yang adil." },
  { name: "Bukti", desc: "Dampak bersih terhadap keuntungan", help: "Keberhasilan diukur dari tambahan kontribusi bersih, bukan klik atau penukaran voucher." },
  { name: "Keputusan", desc: "Scale up, ubah, atau hentikan", help: "Aturan keputusan ditetapkan sebelum eksperimen sehingga tidak bisa dipengaruhi hasil." },
];

const filter = { phase: null, status: null };

export async function renderHome(root, ctx) {
  ctx.setCrumbs(["Decision Intelligence", "Beranda"]);
  ctx.setEnv(`<span class="pill info">Shadow · tidak ada eksekusi otomatis</span>`);
  const draw = (p) => {
    const live = p.engines.filter((e) => e.live);
    const prm = live.find((e) => e.id === "promotion")?.runtime;
    const running = p.engines.filter((e) => ["shadow", "built", "partial"].includes(e.status)).length;
    const now = p.phases.find((ph) => ph.state === "now");
    root.innerHTML = `
      <div class="hero"><div class="eyebrow">PEPITO Decision Intelligence Platform</div>
        <h2>Mesin keputusan yang belajar dari data, bertindak dalam batas yang ditetapkan manajemen</h2>
        <p>Program hyper-personalization dibangun sebagai ${p.engines.length} modul dalam ${p.layers.length} lapisan: memahami pelanggan, memutuskan tindakan, menyampaikannya, dan membuktikan nilainya. Setiap tindakan hanya diteruskan jika terbukti menambah keuntungan.</p>
        <div class="reasons">
          <div><b>${running} / ${p.engines.length}</b>modul sudah berjalan atau sebagian dibangun · ${live.length} mesin aktif</div>
          <div><b>${prm?.audience ? num(prm.audience.population) : "—"}</b>member dapat dijangkau kanal app${prm?.audience ? ` · ${num(prm.audience.eligible)} memenuhi syarat` : ""}</div>
          <div><b>${prm?.headline ? (prm.headline.status === "GO" ? esc(title(prm.headline.category)) : "Tahan") : "…"}</b>rekomendasi terbaru mesin promosi${prm ? ` · data ${esc(prm.as_of)}` : ""}</div>
        </div></div>
      <div class="row home-top mt2"><div class="live-stack">${live.map(liveCard).join("")}</div>${coverage(p)}</div>
      ${p.catalog_error ? `<div class="err mt2">Katalog modul gagal dibaca ulang, tampilan memakai versi terakhir yang valid: ${esc(p.catalog_error)}</div>` : ""}
      <div class="mt2">${activityCard(p)}</div>
      <div class="card mt2"><div class="card-h"><h3>Roadmap program</h3>${tip("Tahap berikutnya dimulai saat kriteria tahap sebelumnya terpenuhi, bukan berdasarkan jadwal. Klik satu tahap untuk menyorot modulnya di peta.")}
        <span class="sub">posisi saat ini: Tahap ${now ? now.no : "—"} · ${now ? esc(now.name) : ""}</span></div>${roadmap(p, filter)}</div>
      <div class="map-h mt2"><div><h3>Peta platform ${docButton("program", "Program Hyper-Personalization PEPITO", "Penjelasan program")}</h3><p class="small muted">Alur dari atas ke bawah: data menjadi intelligence, intelligence menjadi keputusan, keputusan sampai ke pelanggan dan tim, lalu hasilnya diukur dan dijaga.</p></div>${filters(p, filter)}</div>
      <div class="layers">${layerMap(p, filter)}</div>
      <div class="card mt2"><div class="card-h"><h3>Siklus keputusan yang sama untuk semua mesin aksi</h3>${tip("Prinsip ini yang membuat keputusan mesin bisa dipertanggungjawabkan: tidak ada tindakan yang diteruskan tanpa bukti.")}</div>
        ${flowDiagram(LOOP.map((n) => ({ ...n, tone: "pos" })), { planned: false })}</div>`;
    root.querySelectorAll(".ecard, .mtile").forEach((c) => {
      c.addEventListener("click", () => ctx.go(`#/engine/${c.dataset.id}`));
      c.addEventListener("keydown", (ev) => { if (ev.key === "Enter") ctx.go(`#/engine/${c.dataset.id}`); });
    });
    bindDocs(root);
    root.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => {
      const v = b.dataset.val;
      filter[b.dataset.kind] = v === "" ? null : b.dataset.kind === "phase" ? Number(v) : v;
      draw(p);
    }));
    root.querySelectorAll(".roadmap .ph").forEach((el) => el.addEventListener("click", () => {
      const n = Number(el.dataset.phase);
      filter.phase = filter.phase === n ? null : n;
      draw(p);
      root.querySelector(".map-h").scrollIntoView({ behavior: "smooth", block: "start" });
    }));
    root.querySelectorAll(".flow .node").forEach((n) => { n.style.cursor = "default"; });
    return prm;
  };
  let prm = draw(ctx.platform);
  const poll = async () => {
    if (!document.body.contains(root) || (location.hash && location.hash !== "#/")) return;
    const busy = prm && prm.state !== "ready" && prm.state !== "error";
    const p = await api("/api/platform");
    prm = draw(p);
    setTimeout(poll, busy ? 4000 : 60000);
  };
  setTimeout(poll, 4000);
}
