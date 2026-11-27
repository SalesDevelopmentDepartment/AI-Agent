import { esc, num, pct, rp, title } from "../../core/dom.js";

export const evaluated = (cands) => cands.filter((c) => c.detectability_ratio !== null && c.detectability_ratio !== undefined);
export const passed = (cands) => cands.filter((c) => c.status === "layak");

export function ratioAt(c, lift, threshold) {
  const r = (c.detectability_ratio * lift) / (c.assumed_lift || 1);
  return { ratio: r, ok: r >= threshold };
}

export function sensitivity(cands, threshold) {
  const ev = evaluated(cands);
  const pts = [];
  for (let l = 0.05; l <= 1.5001; l += 0.05) pts.push({ x: +l.toFixed(2), y: ev.filter((c) => ratioAt(c, l, threshold).ok).length });
  const breakeven = ev.length ? Math.min(...ev.map((c) => (threshold * (c.assumed_lift || 1)) / c.detectability_ratio)) : null;
  return { points: pts, breakeven };
}

export function requiredLift(c) {
  return c.category_contribution_s1 > 0 ? c.MDE_theta_H / c.category_contribution_s1 : null;
}

export function chosen(plan) {
  return (plan.candidates || []).find((c) => c.category === plan.category);
}

export function headline(plan) {
  const c = chosen(plan);
  if (plan.status === "GO" && c) {
    return { title: `Uji promosi diskon ${c.discount_pct}% untuk ${esc(title(plan.category))} kepada ${num(c.vouchers)} member`,
      text: `Dari ${evaluated(plan.candidates).length} departemen yang dievaluasi, ${esc(title(plan.category))} memiliki peluang terbesar untuk dibuktikan dampaknya. `
        + `Promo dijalankan sebagai eksperimen: sebagian member target menerima voucher, sisanya menjadi pembanding.` };
  }
  if (plan.status === "POSTPONE") return { title: "Eksperimen ditunda ke periode yang lebih representatif", text: esc((plan.reasons || []).join("; ")) };
  return { title: "Tahan promosi: belum ada kategori yang dampaknya dapat dibuktikan",
    text: `Dengan jangkauan dan batas governance saat ini, efek promo yang realistis lebih kecil dari efek terkecil yang dapat dideteksi eksperimen. `
      + `Menjalankan promo dalam kondisi ini menghabiskan voucher tanpa menghasilkan bukti.` };
}

export function sensitivityNarrative(plan, gov) {
  const s = sensitivity(plan.candidates || [], gov.min_plausible_effect_to_mde);
  const cur = gov.assumed_max_category_lift;
  if (s.breakeven === null) return "Belum ada kategori yang dapat dievaluasi.";
  const be = s.breakeven;
  return plan.status === "GO"
    ? `Rekomendasi ini bergantung pada asumsi bahwa promo mampu menaikkan kontribusi kategori hingga <b>${pct(cur, 0)}</b>. Keputusan berubah menjadi <b>tahan</b> jika asumsi diturunkan di bawah <b>${pct(be, 0)}</b>.`
    : `Dengan asumsi kenaikan <b>${pct(cur, 0)}</b> tidak ada kategori yang lolos. Kategori pertama baru lolos jika asumsi dinaikkan ke <b>${pct(be, 0)}</b>.`;
}

export function categoryNarrative(c) {
  const need = requiredLift(c);
  if (!c.strata) return "Kategori berhenti sebelum perhitungan statistik.";
  return `Agar dampaknya terbukti, promo harus menambah kontribusi ${esc(title(c.category))} sekitar <b>${pct(need, 0)}</b> `
    + `(${rp(c.MDE_theta_H)} dari rata-rata ${rp(c.category_contribution_s1)} per member target per ${c.treatment_days + c.post_days} hari).`;
}
