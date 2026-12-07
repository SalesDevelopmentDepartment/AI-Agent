import { el, esc, num, pct, rp, title } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { pill, table } from "../../core/ui.js";
import { pairedBars } from "../../core/charts.js";
import { evaluated, passed, requiredLift } from "./narrative.js";

const P1 = "P(Z=1|S=1)", P0 = "P(Z=1|S=0)";

function strata(st) {
  const r = (k, label) => st[k] ? `<tr><td>${label}</td><td class="num">${num(st[k].n)}</td><td class="num">${rp(st[k].mean_y)}</td><td class="num">${rp(Math.sqrt(st[k].var_y))}</td>
    <td class="num">${num(st[k].rho, 2)}</td><td class="num">${pct(st[k].rho ** 2, 0)}</td></tr>` : "";
  return `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Kelompok</th><th class="num">Member</th><th class="num">Rata-rata</th><th class="num">Simpangan</th>
    <th class="num">ρ</th><th class="num">Varians dibuang</th></tr></thead>${r("1", "Target (S=1)")}${r("0", "Non-target (S=0)")}</table></div>`;
}

function step(n, cls, head, body) {
  return `<div class="s ${cls}"><div class="k">${n}</div><h4>${head}</h4>${body}</div>`;
}

export function detailHtml(c) {
  if (!c.strata) {
    return `<div class="stepper">${step(1, "fail", "Ekonomi", `<p>Margin ${pct(c.margin)} · tidak ada diskon yang lolos batas margin</p>`)}</div>`;
  }
  const s1 = c.strata["1"], d = c.designs.find((x) => x.design === c.design) || {};
  const n1 = c.n_eligible * c.top_share, zp = c.MDE_theta_H / c.SE_theta_H - c.z_final;
  const ok = c.status === "layak";
  return `<div class="stepper">
    ${step(1, "pass", "Ekonomi", `<p>Margin ${pct(c.margin)} · diskon layak <b>${esc((c.feasible_discounts || []).join("%, "))}%</b></p>
      <div class="formula">margin setelah diskon = (margin − diskon) ÷ (1 − diskon) = (${num(c.margin, 3)} − ${num(c.discount_pct / 100, 2)}) ÷ ${num(1 - c.discount_pct / 100, 2)} = <em>${pct(c.margin_after_discount)}</em></div>`)}
    ${step(2, "pass", "Populasi", `<p><b>${num(c.n_eligible)}</b> eligible · target ±${num(n1)} (top ${pct(c.top_share, 0)})</p>`)}
    ${step(3, "pass", "Variansi historis", `<p class="small muted">Periode ${esc(c.hist_window[0])} – ${esc(c.hist_window[1])} · kontribusi seluruh belanja</p>${strata(c.strata)}`)}
    ${step(4, "pass", "MDE", `<p>Desain <b>${esc(c.design)}</b> · ${pct(d[P1], 0)} target menerima voucher</p>
      <div class="formula">varians setelah CUPED = ${num(Math.sqrt(s1.var_y))}² × (1 − ${num(s1.rho ** 2, 3)}) = ${num(s1.var_adj)}
SE  = √( var ÷ (n·P) + var ÷ (n·(1−P)) ) = <em>${rp(c.SE_theta_H)}</em>
MDE = (z ${num(c.z_final, 3)} + z_power ${num(zp, 3)}) × SE = <em>${rp(c.MDE_theta_H)}</em> per member target</div>
      ${table(c.designs.map((x) => ({ ...x, on: x.design === c.design })), [
        { label: "Desain", render: (x) => esc(x.design) + (x.on ? " " + pill("PASS", "dipilih") : "") },
        { label: "Voucher target", num: true, render: (x) => pct(x[P1], 0) }, { label: "Voucher non-target", num: true, render: (x) => pct(x[P0], 0) },
        { label: "Voucher", num: true, render: (x) => num(x.vouchers) }, { label: "MDE", num: true, render: (x) => rp(x.MDE_theta_H) }])}`)}
    ${step(5, ok ? "pass" : "fail", "Kelayakan", `
      <div class="formula">efek realistis = kontribusi ${esc(title(c.category))} per target ${rp(c.category_contribution_s1)} × asumsi kenaikan ${pct(c.assumed_lift, 0)} = <em>${rp(c.plausible_effect)}</em>
rasio = ${rp(c.plausible_effect)} ÷ ${rp(c.MDE_theta_H)} = <em>${num(c.detectability_ratio, 2)}</em>   batas ≥ ${num(c.threshold, 1)}</div>
      <div class="small muted mt">Kenaikan wajib ${pct(requiredLift(c), 0)} · asumsi ${pct(c.assumed_lift, 0)}</div>`)}
    ${step(6, ok ? "pass" : "", "Voucher", `<div class="formula">nilai maksimum per voucher = ${c.discount_pct}% × harga rata-rata ${rp(c.avg_unit_price)} × maks unit = ${rp(c.face_value)}
eksposur maksimum = ${num(c.vouchers)} voucher × ${rp(c.face_value)} = <em>${rp(c.max_discount_liability)}</em></div>`)}
  </div>`;
}

function openDrawer(c, ctx) {
  const bg = el('<div class="drawer-bg"></div>');
  const dr = el(`<aside class="drawer"><div class="dh"><h2>${esc(title(c.category))}</h2>${pill(c.status)}<button class="btn ghost" id="x" aria-label="Tutup">${icon("x")}</button></div>
    <div class="db">${detailHtml(c)}<div class="mt"><button class="btn primary" id="sim">${icon("sliders")}Governance</button></div></div></aside>`);
  const close = () => { bg.remove(); dr.remove(); document.removeEventListener("keydown", esc_); };
  const esc_ = (e) => { if (e.key === "Escape") close(); };
  bg.onclick = close; dr.querySelector("#x").onclick = close;
  dr.querySelector("#sim").onclick = () => { close(); ctx.go("#/platform/governance"); };
  document.addEventListener("keydown", esc_);
  document.body.append(bg, dr);
}

export async function render(root, ctx) {
  const p = await ctx.store.get("plan");
  const b = p.baseline, rows = b.candidates || [], ev = evaluated(rows), ok = passed(rows);
  const bars = rows.map((c, i) => ({ i, label: title(c.category), a: c.plausible_effect, b: c.MDE_theta_H, ratio: c.detectability_ratio, ok: c.status === "layak" }))
    .filter((r) => r.b).sort((x, y) => (y.ratio || 0) - (x.ratio || 0));
  root.innerHTML = `<div class="small muted" style="margin-bottom:12px">${ok.length} dari ${ev.length} lolos${b.status === "GO" ? ` · dipilih <b>${esc(title(b.category))}</b>` : ""}</div>
    <div class="row cols-2">
      <div class="card"><div class="card-h"><h3>Efek vs MDE</h3><span class="sub">rasio</span></div>
        ${pairedBars(bars, { aLabel: "efek", bLabel: "MDE", okLabel: "lolos" })}</div>
      <div class="card"><div class="card-h"><h3>Kandidat</h3></div>
        ${table(rows, [
          { label: "Kandidat", render: (c) => esc(title(c.category)) },
          { label: "Status", render: (c) => pill(c.status) },
          { label: "Margin", num: true, render: (c) => pct(c.margin) },
          { label: "Diskon", num: true, render: (c) => (c.discount_pct ? c.discount_pct + "%" : "—") },
          { label: "Rasio", num: true, render: (c) => (c.detectability_ratio ? num(c.detectability_ratio, 2) : "—") },
          { label: "Batas atas / MDE", num: true, render: (c) => (c.upper_bound_ratio !== undefined && c.upper_bound_ratio !== null ? num(c.upper_bound_ratio, 2) : "—") },
        ], { click: true })}</div>
    </div>`;
  root.querySelectorAll("tr.click").forEach((tr) => tr.addEventListener("click", () => openDrawer(rows[+tr.dataset.i], ctx)));
  root.querySelectorAll("[data-i]").forEach((n) => { if (n.tagName === "DIV") n.addEventListener("click", () => openDrawer(rows[+n.dataset.i], ctx)); });
}
