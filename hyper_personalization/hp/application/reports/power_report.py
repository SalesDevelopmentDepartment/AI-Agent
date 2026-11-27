from __future__ import annotations

import math

import pandas as pd

from hp.domain.experiment import power


def power_report(hist: pd.DataFrame, cfg: dict, N_list: list[int]) -> tuple[str, list[pd.DataFrame], dict]:
    st = power.stratum_stats(hist)
    a, d = cfg["analysis"], cfg["design"]
    cost = cfg["offer"].get("variable_cost_per_assigned_account") or 0.0
    p = cfg["targeting"]["top_share"]
    tables = [power.design_table(st, N, p, d["candidates"], a["alpha"], a["power"], a["n_stages"], cost,
                                 d.get("voucher_budget")) for N in N_list]
    L = ["# Power & MDE (dari distribusi historis)", "",
         "| Strata | n historis | mean Y | sd Y | rho(X,Y) | reduksi var CUPED | Y=0 |", "|---|---|---|---|---|---|---|"]
    for s in (1, 0):
        v = st[s]
        L.append(f"| S={s} | {v['n']:,} | {v['mean_y']:,.0f} | {math.sqrt(v['var_y']):,.0f} | {v['rho']:.2f} | "
                 f"{v['rho'] ** 2:.0%} | {v['share_zero_y']:.0%} |")
    for N, tb in zip(N_list, tables):
        L += ["", f"## Populasi eligible N = {N:,}", "",
              "| Desain | P(Z=1/S=1) | P(Z=1/S=0) | Voucher | Voucher S=0 | MDE theta_H (Rp) | MDE delta_HL (Rp) | MDE Delta_eligible (Rp) |",
              "|---|---|---|---|---|---|---|---|"]
        for _, r in tb.iterrows():
            L.append(f"| {r['design']} | {r['P(Z=1|S=1)']:.3f} | {r['P(Z=1|S=0)']:.3f} | {r['vouchers']:,.0f} | "
                     f"{r['vouchers_S0']:,.0f} | {r['MDE_theta_H']:,.0f} | {r['MDE_delta_HL']:,.0f} | {r['MDE_delta_eligible']:,.0f} |")
    L += ["", f"MDE pada alpha={a['alpha']} (O'Brien-Fleming {a['n_stages']} tahap, batas akhir), power={a['power']}. "
          "Asumsi: efek aditif, tanpa interferensi material. Biaya informasi desain stratified = voucher S=0 tambahan "
          "x (biaya - tau_L)."]
    return "\n".join(L) + "\n", tables, st
