from __future__ import annotations

import math

import numpy as np
import pandas as pd

from hp.domain.experiment.sequential import obf_boundaries


def stratum_effect(y, x, z, use_cuped: bool = True) -> dict:
    y, x, z = (np.asarray(v, dtype=float) for v in (y, x, z))
    theta = 0.0
    if use_cuped and len(x) > 2 and np.var(x, ddof=1) > 0:
        theta = float(np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1))
    ya = y - theta * (x - x.mean())
    t, c = ya[z == 1], ya[z == 0]
    if len(t) < 2 or len(c) < 2:
        return {"est": float("nan"), "se": float("nan"), "n_t": len(t), "n_c": len(c), "theta_cuped": theta}
    return {"est": float(t.mean() - c.mean()),
            "se": float(math.sqrt(t.var(ddof=1) / len(t) + c.var(ddof=1) / len(c))),
            "n_t": int(len(t)), "n_c": int(len(c)), "theta_cuped": theta,
            "mean_t_raw": float(y[z == 1].mean()), "mean_c_raw": float(y[z == 0].mean())}


def _ci(est: float, se: float, crit: float) -> tuple[float, float]:
    return est - crit * se, est + crit * se


def estimate(df: pd.DataFrame, alpha: float = 0.05, n_stages: int = 1, stage: int = 1,
             winsor_cap: float | None = None, n_bootstrap: int = 0, seed: int = 0) -> dict:
    crit = obf_boundaries(alpha, n_stages)[stage - 1]
    s, z = df["s_flag"].to_numpy(int), df["z_offer"].to_numpy(int)
    y, x, k = (df[c].to_numpy(float) for c in ("y", "x", "k"))
    H = stratum_effect(y[s == 1], x[s == 1], z[s == 1])
    L = stratum_effect(y[s == 0], x[s == 0], z[s == 0])
    H_raw = stratum_effect(y[s == 1], x[s == 1], z[s == 1], use_cuped=False)
    k_mean = float(k[(s == 1) & (z == 1)].mean()) if ((s == 1) & (z == 1)).any() else 0.0

    p = float(s.mean())
    q = p
    res = {"critical_z": crit, "stage": stage, "n_stages": n_stages, "alpha": alpha,
           "n_accounts": int(len(df)), "share_s1_p": p, "production_penetration_q": q,
           "tau_H": H, "tau_L": L, "tau_H_no_cuped": H_raw, "mean_cost_per_treated_s1": k_mean}

    net = H["est"] - k_mean
    res["primary"] = {"name": "theta_H_net", "est": net, "se": H["se"], "ci": _ci(net, H["se"], crit),
                      "z": net / H["se"] if H["se"] and H["se"] > 0 else float("nan")}
    d_est = H["est"] - L["est"]
    d_se = math.sqrt(H["se"] ** 2 + L["se"] ** 2) if not (math.isnan(H["se"]) or math.isnan(L["se"])) else float("nan")
    res["secondary"] = {"name": "delta_HL", "est": d_est, "se": d_se, "ci": _ci(d_est, d_se, crit)}
    res["derived"] = {
        "delta_targeting": {"est": (1 - p) * d_est, "ci": tuple((1 - p) * v for v in res["secondary"]["ci"])},
        "delta_eligible": {"est": q * (1 - p) * d_est, "ci": tuple(q * (1 - p) * v for v in res["secondary"]["ci"])},
    }
    primary_pass = res["primary"]["ci"][0] > 0
    res["gatekeeping"] = {
        "primary_significant_positive": bool(primary_pass),
        "secondary_confirmatory_allowed": bool(primary_pass),
        "targeting_advantage_confirmed": bool(primary_pass and res["secondary"]["ci"][0] > 0),
    }

    if "arm" in df.columns and {"B", "C"}.issubset(set(df["arm"])):
        a = df["arm"].to_numpy()
        yb, yc = y[a == "B"], y[a == "C"]
        est = yc.mean() - yb.mean()
        se = math.sqrt(yc.var(ddof=1) / len(yc) + yb.var(ddof=1) / len(yb))
        res["policy_itt_C_vs_B_raw"] = {"est": float(est), "se": float(se), "ci": _ci(est, se, crit)}

    if winsor_cap is not None:
        yw = np.minimum(y, winsor_cap)
        Hw = stratum_effect(yw[s == 1], x[s == 1], z[s == 1])
        res["sensitivity_winsorized"] = {"cap": winsor_cap, "theta_H_net": Hw["est"] - k_mean, "se": Hw["se"]}

    if n_bootstrap > 0:
        rng = np.random.default_rng(seed)
        th = H["theta_cuped"]
        ya = y[s == 1] - th * (x[s == 1] - x[s == 1].mean())
        t, c = ya[z[s == 1] == 1], ya[z[s == 1] == 0]
        bs = np.array([rng.choice(t, len(t)).mean() - rng.choice(c, len(c)).mean() for _ in range(n_bootstrap)]) - k_mean
        res["bootstrap_primary_ci95"] = (float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975)))
    return res
