import { esc, fmtDate, num, pct, title, toast } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { errorBox, insight, loader, pageHead, pill, table, tip } from "../../core/ui.js";
import { sensitivityChart } from "../../core/charts.js";
import { evaluated, ratioAt, sensitivity } from "./narrative.js";

const LEVERS = ["assumed_max_category_lift", "min_plausible_effect_to_mde"];
const show = (s, v) => s.type === "percent" ? pct(v, 1) : s.type === "list" ? (v || []).join(", ") + "%" : s.type === "boolean" ? (v ? "ya" : "tidak") : v === null ? "tanpa batas" : num(v, s.step && s.step < 1 ? 2 : 0);
const toIn = (s, v) => s.type === "percent" ? (v === null ? "" : +(v * 100).toFixed(4)) : s.type === "list" ? (v || []).join(", ") : v ?? "";
const fromIn = (s, n) => s.type === "boolean" ? n.checked : s.type === "percent" ? (n.value === "" ? null : +n.value / 100) : s.type === "list" ? n.value : s.type === "nullable_number" && n.value === "" ? null : +n.value;
const same = (s, a, b) => s.type === "list" ? JSON.stringify(a) === JSON.stringify(String(b).split(",").map((x) => +x).filter(Boolean).sort((x, y) => x - y)) : a === b;

function preview(cands, lift, thr) {
  const res = evaluated(cands).map((c) => ({ c, ...ratioAt(c, lift, thr) }));
  const ok = res.filter((r) => r.ok).sort((a, b) => b.ratio - a.ratio);
  return { pass: ok.length, total: res.length, pick: ok[0]?.c.category || null };
}

function field(s, v) {
  const step = s.type === "percent" ? (s.step || 0.01) * 100 : s.step || 1;
  const input = s.type === "boolean" ? `<input type="checkbox" data-k="${s.key}" ${v ? "checked" : ""}>`
    : `<input type="${s.type === "list" ? "text" : "number"}" data-k="${s.key}" value="${esc(toIn(s, v))}" step="${step}">`;
  return `<div class="field" data-f="${s.key}"><div><div class="lab">${esc(s.label)}${s.type === "percent" ? " (%)" : ""}${tip(esc(s.help))}</div>
    <div class="cur">Aktif: ${esc(show(s, v))}</div></div><div>${input}</div></div>`;
}

function summary(head, p) {
  const ok = (p.candidates || []).filter((c) => c.status === "layak").length;
  return `<div class="card"><div class="small muted">${esc(head)}</div><div style="display:flex;align-items:center;gap:10px;margin-top:6px">${pill(p.status)}
    <b style="font:650 18px var(--font-display)">${p.status === "GO" ? esc(title(p.category)) : "Tidak diluncurkan"}</b></div>
    <div class="small muted mt">${ok} dari ${evaluated(p.candidates || []).length} kategori layak${p.status === "GO" ? ` · diskon ${p.offer?.discount_pct}%` : ""}</div></div>`;
}

export async function render(root, ctx) {
  const [p, g] = await Promise.all([ctx.store.get("plan"), ctx.store.get("governance")]);
  const base = p.baseline, gov = g.values, cat = g.catalog;
  const spec = Object.fromEntries(cat.map((s) => [s.key, s]));
  const groups = [...new Set(cat.filter((s) => !LEVERS.includes(s.key)).map((s) => s.group))];
  root.innerHTML = `${pageHead("Bagaimana keputusan berubah jika batas governance diubah?", "Simulasikan perubahan sebelum menyimpannya. Mesin tidak berubah sampai Anda menekan Simpan.")}
    <div class="row cols-2">
      <div class="card"><div class="card-h"><h3>Dua parameter yang paling menentukan</h3>${tip("Pratinjau dihitung langsung di layar karena kedua parameter ini hanya mengubah uji kelayakan. Parameter lain memerlukan perhitungan ulang oleh mesin.")}</div>
        ${LEVERS.map((k) => `<div class="field" data-f="${k}" style="grid-template-columns:minmax(0,1fr) 230px"><div><div class="lab">${esc(spec[k].label)}${tip(esc(spec[k].help))}</div>
          <div class="cur">Aktif: ${esc(show(spec[k], gov[k]))}</div></div><div><input type="range" data-lever="${k}" min="${spec[k].min}" max="${spec[k].max}" step="${spec[k].step}" value="${gov[k]}">
          <div style="display:flex;justify-content:space-between" class="small"><span class="muted">${show(spec[k], spec[k].min)}</span><b data-out="${k}">${show(spec[k], gov[k])}</b><span class="muted">${show(spec[k], spec[k].max)}</span></div></div></div>`).join("")}
        <div id="pv" class="mt"></div></div>
      <div class="card"><div class="card-h"><h3>Jumlah kategori layak pada setiap asumsi</h3></div><div id="sens"></div></div>
    </div>
    <div class="card mt"><div class="card-h"><h3>Batas governance lainnya</h3><span class="sub">perubahan di sini dihitung ulang oleh mesin (±5 detik)</span></div>
      <div class="param-cols">${groups.map((gr) => `<div><div class="page-q" style="margin:14px 0 2px">${esc(gr)}</div>${cat.filter((s) => s.group === gr && !LEVERS.includes(s.key)).map((s) => field(s, gov[s.key])).join("")}</div>`).join("")}</div></div>
    <div class="card mt" style="position:sticky;bottom:12px;z-index:5;box-shadow:var(--shadow-2)"><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
      <span id="chg" class="small muted" style="min-width:150px">Belum ada perubahan</span>
      <button class="btn" id="calc">${icon("gauge")}Hitung ulang penuh</button><button class="btn ghost" id="reset">Kembalikan</button>
      <input class="note" id="note" placeholder="Alasan perubahan (wajib untuk menyimpan)" style="flex:1;min-width:220px">
      ${ctx.platform?.viewer?.can_edit === false ? `<span class="pill plain idle">Hanya-lihat · simpan dari komputer server</span>` : `<button class="btn primary" id="save" disabled>${icon("check")}Simpan sebagai governance aktif</button>`}</div></div>
    <div id="res" class="mt"></div>
    <div class="card mt2"><div class="card-h"><h3>Riwayat perubahan governance</h3><span class="sub">siapa, kapan, apa, dan mengapa</span></div>${history(g.history)}</div>`;

  const lev = () => Object.fromEntries(LEVERS.map((k) => [k, +root.querySelector(`[data-lever="${k}"]`).value]));
  const overrides = () => {
    const o = {};
    for (const [k, v] of Object.entries(lev())) if (Math.abs(v - gov[k]) > 1e-9) o[k] = v;
    root.querySelectorAll("[data-k]").forEach((n) => {
      const s = spec[n.dataset.k], v = fromIn(s, n), ch = !same(s, gov[s.key], v);
      n.closest(".field").classList.toggle("changed", ch);
      if (ch) o[s.key] = v;
    });
    LEVERS.forEach((k) => root.querySelector(`[data-f="${k}"]`).classList.toggle("changed", k in o));
    root.querySelector("#chg").textContent = Object.keys(o).length ? `${Object.keys(o).length} parameter diubah` : "Belum ada perubahan";
    (root.querySelector("#save") || {}).disabled = !Object.keys(o).length;
    return o;
  };
  const drawPreview = () => {
    const l = lev(), pv = preview(base.candidates || [], l.assumed_max_category_lift, l.min_plausible_effect_to_mde);
    const now = preview(base.candidates || [], gov.assumed_max_category_lift, gov.min_plausible_effect_to_mde);
    LEVERS.forEach((k) => { root.querySelector(`[data-out="${k}"]`).textContent = show(spec[k], l[k]); });
    const s = sensitivity(base.candidates || [], l.min_plausible_effect_to_mde);
    root.querySelector("#sens").innerHTML = sensitivityChart(s.points, l.assumed_max_category_lift, s.breakeven, { currentLabel: "pilihan Anda", thresholdLabel: "titik balik", xLabel: "asumsi kenaikan kontribusi kategori" })
      + `<p class="small muted">Titik balik: ${s.breakeven ? pct(s.breakeven, 0) : "—"}. Di bawah titik ini mesin menahan promosi.</p>`;
    const changed = pv.pick !== now.pick;
    root.querySelector("#pv").innerHTML = insight("Pratinjau instan", [`<b>${pv.pass} dari ${pv.total}</b> kategori layak. Rekomendasi: <b>${pv.pick ? esc(title(pv.pick)) : "tahan promosi"}</b>`
      + (changed ? ` <span class="pill warn">berubah dari ${now.pick ? esc(title(now.pick)) : "tahan"}</span>` : "")]);
    overrides();
  };
  root.querySelectorAll("[data-lever]").forEach((n) => n.addEventListener("input", drawPreview));
  root.querySelectorAll("[data-k]").forEach((n) => n.addEventListener("input", overrides));
  root.querySelector("#reset").onclick = () => render(root, ctx);
  root.querySelector("#calc").onclick = async () => {
    const out = root.querySelector("#res");
    out.innerHTML = loader("Mesin menghitung ulang rencana");
    try { out.innerHTML = compare(await ctx.store.post("plan", { overrides: overrides() })); } catch (e) { out.innerHTML = errorBox(e); }
  };
  (root.querySelector("#save") || {}).onclick = async () => {
    const note = root.querySelector("#note").value.trim();
    if (!note) { toast("Tuliskan alasan perubahan agar tercatat di riwayat"); root.querySelector("#note").focus(); return; }
    try {
      const r = await ctx.store.post("governance", { overrides: overrides(), note });
      ctx.store.reset();
      toast(r.saved ? "Governance disimpan. Mesin memakai nilai baru mulai langkah berikutnya." : "Tidak ada perubahan");
      render(root, ctx);
    } catch (e) { toast(e.message); }
  };
  drawPreview();
}

function compare(r) {
  const ch = r.diff.filter((d) => d.changed);
  return `<div class="row cols-2">${summary("Governance aktif", r.baseline)}${summary("Dengan perubahan Anda", r.scenario)}</div>
    <div class="card mt"><div class="card-h"><h3>Dampak per kategori</h3><span class="sub">${ch.length} kategori berubah</span></div>
    ${table(r.diff, [{ label: "Departemen", render: (d) => (d.changed ? "● " : "") + esc(title(d.category)) },
      { label: "Sekarang", render: (d) => pill(d.status_before) }, { label: "Dengan perubahan", render: (d) => pill(d.status_after) },
      { label: "Diskon", num: true, render: (d) => `${d.discount_before ?? "—"} → ${d.discount_after ?? "—"}` },
      { label: "Rasio", num: true, render: (d) => `${num(d.ratio_before, 2)} → ${num(d.ratio_after, 2)}` }])}</div>`;
}

function history(h) {
  if (!h.length) return '<div class="empty">Belum ada perubahan yang disimpan.</div>';
  return `<div class="timeline">${h.map((e) => `<div class="ev"><div class="d">${esc(fmtDate(e.at.slice(0, 10)))}<br>${esc(e.at.slice(11, 16))}</div><div class="pt"></div>
    <div><b>${esc(e.note)}</b> <span class="small muted">· ${esc(e.author)}</span><div class="small muted">${Object.entries(e.changes).map(([k, v]) => `${esc(k)}: ${esc(JSON.stringify(v.from))} → ${esc(JSON.stringify(v.to))}`).join("<br>")}</div></div></div>`).join("")}</div>`;
}
