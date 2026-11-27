from __future__ import annotations

import math


def _fmt(v: float) -> str:
    return "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:,.0f}"


def render_report(res: dict, decision: dict, title: str = "Evaluasi Eksperimen") -> str:
    P, S = res["primary"], res["secondary"]
    lines = [
        f"# {title}", "",
        f"- Tahap: {res['stage']} dari {res['n_stages']} | z kritis: {res['critical_z']:.3f} | alpha: {res['alpha']}",
        f"- Account dianalisis (ITT): {res['n_accounts']:,} | proporsi S=1 (p): {res['share_s1_p']:.3f}", "",
        "## Keputusan", "", f"**{decision['code']}** — {decision['penjelasan']}", "",
        *([f"> Peringatan: {decision['peringatan_presisi']}", ""] if decision.get("peringatan_presisi") else []),
        "## Primary: theta_H_net (Rp per account terpilih)", "",
        f"- Estimasi: {_fmt(P['est'])} | SE: {_fmt(P['se'])} | CI: [{_fmt(P['ci'][0])}, {_fmt(P['ci'][1])}]",
        f"- tau_H (CUPED): {_fmt(res['tau_H']['est'])} (n_t={res['tau_H']['n_t']}, n_c={res['tau_H']['n_c']}, "
        f"theta_cuped={res['tau_H']['theta_cuped']:.3f})",
        f"- tau_H tanpa CUPED: {_fmt(res['tau_H_no_cuped']['est'])} (SE {_fmt(res['tau_H_no_cuped']['se'])})",
        f"- Biaya variabel rata-rata per penerima S=1: {_fmt(res['mean_cost_per_treated_s1'])}", "",
        "## Key secondary: delta_HL = tau_H - tau_L", "",
        f"- tau_L: {_fmt(res['tau_L']['est'])} (n_t={res['tau_L']['n_t']}, n_c={res['tau_L']['n_c']})",
        f"- delta_HL: {_fmt(S['est'])} | CI: [{_fmt(S['ci'][0])}, {_fmt(S['ci'][1])}]",
        f"- Confirmatory diizinkan (gatekeeping): {res['gatekeeping']['secondary_confirmatory_allowed']} | "
        f"keunggulan targeting terbukti: {res['gatekeeping']['targeting_advantage_confirmed']}",
        f"- Turunan: Delta_targeting = {_fmt(res['derived']['delta_targeting']['est'])}; "
        f"Delta_eligible = {_fmt(res['derived']['delta_eligible']['est'])}", "",
    ]
    if "policy_itt_C_vs_B_raw" in res:
        r = res["policy_itt_C_vs_B_raw"]
        lines += ["## Konfirmasi operasional: ITT arm C vs B (tanpa CUPED)", "",
                  f"- {_fmt(r['est'])} | CI: [{_fmt(r['ci'][0])}, {_fmt(r['ci'][1])}]", ""]
    if "sensitivity_winsorized" in res:
        r = res["sensitivity_winsorized"]
        lines += ["## Sensitivity (bukan primary)", "",
                  f"- Winsorized pada {_fmt(r['cap'])}: theta_H_net = {_fmt(r['theta_H_net'])} (SE {_fmt(r['se'])})"]
    if "bootstrap_primary_ci95" in res:
        b = res["bootstrap_primary_ci95"]
        lines += [f"- Bootstrap CI 95% primary: [{_fmt(b[0])}, {_fmt(b[1])}]"]
    return "\n".join(lines) + "\n"
