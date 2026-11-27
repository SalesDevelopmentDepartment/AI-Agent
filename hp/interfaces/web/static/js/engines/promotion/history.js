import { el, esc, fmtDate, num } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { errorBox, loader, markdown, pageHead, pill, table } from "../../core/ui.js";

const EVENT = { LAUNCH: "Eksperimen diluncurkan", LAUNCH_COHORT2: "Cohort 2 diluncurkan", DECISION: "Keputusan akhir",
  EVALUATE_STAGE1: "Evaluasi interim", EVALUATE_STAGE2: "Evaluasi akhir", PRODUCTION_ROLLOUT: "Rollout produksi",
  NO_GO: "Tidak diluncurkan", POSTPONE: "Ditunda" };

function detail(k, v) {
  if (v === null || v === undefined) return "";
  return `${esc(k.replaceAll("_", " "))}: ${esc(typeof v === "object" ? JSON.stringify(v) : v)}`;
}

function runView(r) {
  return r.files.map((f) => {
    const h = `<h4 style="display:flex;gap:8px;align-items:center;margin:18px 0 8px">${f.restricted ? `<span style="width:15px;height:15px;color:var(--gold)">${icon("lock")}</span>` : ""}${esc(f.name)}
      ${f.rows !== undefined ? `<span class="small muted">${num(f.rows)} baris</span>` : ""}</h4>`;
    if (f.name.endsWith(".md")) return h + `<div class="card">${markdown(f.content)}</div>`;
    if (f.content) return h + `<div class="formula">${esc(JSON.stringify(f.content, null, 2))}</div>`;
    if (f.aggregate) return h + table(f.aggregate, Object.keys(f.aggregate[0] || {}).map((k) => ({ label: k, key: k, num: true })));
    if (f.preview?.length) return h + table(f.preview.slice(0, 25), Object.keys(f.preview[0]).map((k) => ({ label: k, render: (x) => esc(typeof x[k] === "number" ? num(x[k], Math.abs(x[k]) < 10 ? 3 : 0) : x[k]) })));
    return h + (f.restricted ? '<p class="small muted">Berisi ID member. Hanya dibaca oleh sistem eksekusi dan tidak ditampilkan.</p>' : "");
  }).join("");
}

export async function render(root, ctx) {
  const eng = await ctx.store.get("engine");
  const st = eng.state;
  const hist = (st?.history || []).slice().reverse();
  root.innerHTML = `${pageHead("Apa yang sudah diputuskan mesin sejauh ini?", "Jejak audit setiap langkah mesin, dari rencana sampai paket tindakan")}
    <div class="row cols-2">
      <div class="card"><div class="card-h"><h3>Status mesin</h3>${st ? pill(st.status === "IDLE" ? "idle" : "warn", st.status === "IDLE" ? "Menunggu siklus berikutnya" : "Eksperimen berjalan") : ""}</div>
        ${st ? `<div class="memo"><div>Siklus</div><div>${num(st.cycle)}</div>
          <div>Eksperimen aktif</div><div>${st.active ? `${esc(st.active.experiment_id)}<div class="small muted">mulai ${esc(fmtDate(st.active.t0_c1))} · evaluasi ${esc(fmtDate(st.active.c1_end))}</div>` : "—"}</div>
          <div>Produksi</div><div>${st.production.length ? st.production.map((p) => `${esc(p.category)} sejak ${esc(fmtDate(p.since))}`).join("<br>") : "—"}</div>
          <div>Dikeluarkan</div><div>${Object.keys(st.excluded || {}).length ? esc(Object.keys(st.excluded).join(", ")) : "—"}</div></div>`
          : '<div class="empty">Belum ada state mesin di folder ini.</div>'}</div>
      <div class="card"><div class="card-h"><h3>Log keputusan</h3><span class="sub">${hist.length} peristiwa</span></div>
        ${hist.length ? `<div class="timeline">${hist.map((e) => `<div class="ev"><div class="d">${esc(fmtDate(e.date))}</div><div class="pt"></div>
          <div><b>${esc(EVENT[e.event] || e.event)}</b><div class="small muted">${Object.entries(e).filter(([k]) => !["date", "event"].includes(k)).map(([k, v]) => detail(k, v)).filter(Boolean).join(" · ")}</div></div></div>`).join("")}</div>`
          : '<div class="empty">Belum ada peristiwa.</div>'}</div>
    </div>
    <div class="card mt"><div class="card-h"><h3>Folder hasil per langkah</h3><span class="sub">${esc(eng.state_dir)}</span></div>
      ${eng.runs.length ? table(eng.runs, [{ label: "Langkah", render: (r) => esc(r.name) }, { label: "File", num: true, render: (r) => num(r.files.length) },
        { label: "", render: () => `<span style="color:var(--brand);width:16px;height:16px;display:inline-block">${icon("chevron")}</span>` }], { click: true }) : '<div class="empty">Belum ada folder hasil.</div>'}</div>`;
  root.querySelectorAll("tr.click").forEach((tr) => tr.addEventListener("click", async () => {
    const run = eng.runs[+tr.dataset.i];
    const bg = el('<div class="drawer-bg"></div>');
    const dr = el(`<aside class="drawer"><div class="dh"><h2>${esc(run.name)}</h2><button class="btn ghost" id="x">${icon("x")}</button></div><div class="db">${loader("Membuka")}</div></aside>`);
    const close = () => { bg.remove(); dr.remove(); };
    bg.onclick = close; dr.querySelector("#x").onclick = close;
    document.body.append(bg, dr);
    try { dr.querySelector(".db").innerHTML = runView(await ctx.store.run(run.name)); } catch (e) { dr.querySelector(".db").innerHTML = errorBox(e); }
  }));
}
