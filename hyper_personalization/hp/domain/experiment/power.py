from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd

from hp.domain.experiment.estimation import stratum_effect
from hp.domain.experiment.randomization import offer_probabilities
from hp.domain.experiment.sequential import obf_boundaries


_N = NormalDist()


def stratum_stats(hist: pd.DataFrame) -> dict:
    out = {}
    for s in (1, 0):
        sub = hist[hist["s_flag"] == s]
        y, x = sub["y"].to_numpy(float), sub["x"].to_numpy(float)
        rho = float(np.corrcoef(x, y)[0, 1]) if len(sub) > 2 and x.std() > 0 and y.std() > 0 else 0.0
        out[s] = {"n": int(len(sub)), "mean_y": float(y.mean()), "var_y": float(y.var(ddof=1)),
                  "rho": rho, "var_adj": float(y.var(ddof=1) * (1 - rho ** 2)),
                  "share_zero_y": float((y == 0).mean())}
    return out


def _se(var: float, n: float, P: float) -> float:
    if n <= 0 or P <= 0 or P >= 1:
        return float("inf")
    return math.sqrt(var / (n * P) + var / (n * (1 - P)))


def analytic_row(name: str, n1: float, n0: float, var1: float, var0: float, P1: float, P0: float,
                 alpha: float, power: float, n_stages: int, cost_per_voucher: float) -> dict:
    crit = obf_boundaries(alpha, n_stages)[-1]
    m = crit + _N.inv_cdf(power)
    se_h, se_l = _se(var1, n1, P1), _se(var0, n0, P0)
    se_d = math.sqrt(se_h ** 2 + se_l ** 2)
    p = n1 / (n1 + n0)
    vouchers = n1 * P1 + n0 * P0
    return {"design": name, "P(Z=1|S=1)": P1, "P(Z=1|S=0)": P0,
            "vouchers": vouchers, "vouchers_S0": n0 * P0, "voucher_cost": vouchers * cost_per_voucher,
            "SE_theta_H": se_h, "MDE_theta_H": m * se_h,
            "SE_delta_HL": se_d, "MDE_delta_HL": m * se_d,
            "MDE_delta_eligible": p * (1 - p) * m * se_d}


def optimal_allocation(n1: int, n0: int, var1: float, var0: float, budget: int,
                       objective: str = "delta") -> tuple[float, float]:
    best, best_t = float("inf"), None
    lo, hi = max(2, budget - (n0 - 2)), min(n1 - 2, budget - 2)
    for t1 in range(lo, hi + 1):
        t0 = budget - t1
        v = var1 * (1 / t1 + 1 / (n1 - t1))
        if objective == "delta":
            v += var0 * (1 / t0 + 1 / (n0 - t0))
        if v < best:
            best, best_t = v, t1
    if best_t is None:
        raise ValueError("Budget voucher tidak feasible untuk ukuran strata ini.")
    return best_t / n1, (budget - best_t) / n0


def design_table(stats: dict, N: int, p_share: float, designs: dict, alpha: float, power: float,
                 n_stages: int, cost_per_voucher: float, budget: int | None = None) -> pd.DataFrame:
    n1, n0 = N * p_share, N * (1 - p_share)
    v1, v0 = stats[1]["var_adj"], stats[0]["var_adj"]
    rows = []
    for name, d in designs.items():
        P1, P0 = offer_probabilities(d)
        rows.append(analytic_row(name, n1, n0, v1, v0, P1, P0, alpha, power, n_stages, cost_per_voucher))
    if budget and 4 < budget < N - 4:
        P1, P0 = optimal_allocation(int(n1), int(n0), v1, v0, int(budget))
        rows.append(analytic_row(f"optimal_delta@budget={budget}", n1, n0, v1, v0, P1, P0,
                                 alpha, power, n_stages, cost_per_voucher))
    return pd.DataFrame(rows)


def monte_carlo_power(hist: pd.DataFrame, design: dict, N: int, p_share: float, tau_h: float,
                      tau_l: float, cost_per_voucher: float, alpha: float = 0.05, n_stages: int = 1,
                      n_sims: int = 300, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    crit = obf_boundaries(alpha, n_stages)[-1]
    P1, P0 = offer_probabilities(design)
    n1 = int(round(N * p_share)); n0 = N - n1
    pools = {s: hist[hist["s_flag"] == s][["x", "y"]].to_numpy(float) for s in (1, 0)}
    rej_p, rej_d = 0, 0
    for _ in range(n_sims):
        res = {}
        for s, n, P, tau in ((1, n1, P1, tau_h), (0, n0, P0, tau_l)):
            xy = pools[s][rng.integers(0, len(pools[s]), n)]
            z = (rng.random(n) < P).astype(int)
            res[s] = stratum_effect(xy[:, 1] + z * tau, xy[:, 0], z)
        net = res[1]["est"] - cost_per_voucher
        rej_p += (net / res[1]["se"]) > crit
        d_se = math.sqrt(res[1]["se"] ** 2 + res[0]["se"] ** 2)
        rej_d += ((res[1]["est"] - res[0]["est"]) / d_se) > crit
    return {"design": design.get("type"), "N": N, "tau_h": tau_h, "tau_l": tau_l, "n_sims": n_sims,
            "power_primary_net_positive": rej_p / n_sims, "power_delta_HL_positive": rej_d / n_sims}
