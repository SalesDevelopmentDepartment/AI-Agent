from __future__ import annotations

import hashlib
import hmac

import numpy as np
import pandas as pd


def hmac_uniform(ids, secret: bytes, salt: str) -> np.ndarray:
    out = np.empty(len(ids), dtype=float)
    for i, v in enumerate(ids):
        d = hmac.new(secret, f"{salt}|{v}".encode(), hashlib.sha256).digest()
        out[i] = int.from_bytes(d[:8], "big") / 2.0 ** 64
    return out


def pseudonymize(ids, secret: bytes) -> np.ndarray:
    return np.array([hmac.new(secret, f"pid|{v}".encode(), hashlib.sha256).hexdigest()[:20] for v in ids])


def offer_probabilities(design: dict) -> tuple[float, float]:
    t = design["type"]
    if t == "three_arm":
        sh, q = design["shares"], design["q"]
        return sh["C"] + sh["B"] * q, sh["B"] * q
    if t == "stratified":
        return design["p_treat_s1"], design["p_treat_s0"]
    if t == "hybrid":
        c = design["share_c"]
        return c + (1 - c) * design["p_treat_s1"], (1 - c) * design["p_treat_s0"]
    if t == "custom_probs":
        return design["p_treat_s1"], design["p_treat_s0"]
    raise ValueError(f"Desain tidak dikenal: {t}")


def assign(targeting: pd.DataFrame, design: dict, experiment_id: str, secret: bytes,
           policy_version: str, assigned_at: str, unit_col: str = "account_id") -> pd.DataFrame:
    if not design or not design.get("type"):
        raise ValueError("design.type belum ditetapkan (keputusan Phase 0).")
    df = targeting.reset_index(drop=True)
    units = df[unit_col].astype(str).to_numpy()
    s = df["s_flag"].to_numpy(int)
    u_arm = hmac_uniform(units, secret, f"{experiment_id}|arm")
    u_off = hmac_uniform(units, secret, f"{experiment_id}|offer")
    t = design["type"]
    if t == "three_arm":
        sh, q = design["shares"], design["q"]
        arm = np.where(u_arm < sh["A"], "A", np.where(u_arm < sh["A"] + sh["B"], "B", "C"))
        p_arm = np.select([arm == "A", arm == "B"], [sh["A"], sh["B"]], sh["C"])
        p_off_arm = np.select([arm == "A", arm == "B"], [0.0, q], s.astype(float))
        z = np.select([arm == "A", arm == "B"], [0, (u_off < q).astype(int)], s)
    elif t in ("stratified", "custom_probs"):
        arm = np.full(len(df), "S")
        p_arm = np.ones(len(df))
        p_off_arm = np.where(s == 1, design["p_treat_s1"], design["p_treat_s0"])
        z = (u_off < p_off_arm).astype(int)
    elif t == "hybrid":
        c = design["share_c"]
        in_c = u_arm < c
        arm = np.where(in_c, "C", "S")
        p_arm = np.where(in_c, c, 1 - c)
        p_strat = np.where(s == 1, design["p_treat_s1"], design["p_treat_s0"])
        p_off_arm = np.where(in_c, s.astype(float), p_strat)
        z = np.where(in_c, s, (u_off < p_strat).astype(int))
    else:
        raise ValueError(f"Desain tidak dikenal: {t}")
    p1, p0 = offer_probabilities(design)
    return pd.DataFrame({
        "experiment_id": experiment_id,
        "account_pid": pseudonymize(df["account_id"].astype(str).to_numpy(), secret),
        "unit_pid": pseudonymize(units, secret),
        "design_type": t,
        "arm": arm,
        "s_flag": s,
        "targeting_score": df["score"].to_numpy(float),
        "z_offer": z.astype(int),
        "p_arm": p_arm,
        "p_offer_given_arm": p_off_arm,
        "p_offer_given_s": np.where(s == 1, p1, p0),
        "policy_version": policy_version,
        "assigned_at": assigned_at,
    })


def balance_check(assign_df: pd.DataFrame, covariates: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    df = assign_df.merge(covariates, on="account_pid", how="left")
    rows = []
    for s in (1, 0):
        sub = df[df["s_flag"] == s]
        for c in cols:
            a, b = sub.loc[sub["z_offer"] == 1, c], sub.loc[sub["z_offer"] == 0, c]
            sd = np.sqrt((a.var() + b.var()) / 2)
            rows.append({"stratum": f"S={s}", "covariate": c, "mean_z1": a.mean(), "mean_z0": b.mean(),
                         "smd": (a.mean() - b.mean()) / sd if sd > 0 else 0.0, "n_z1": len(a), "n_z0": len(b)})
    return pd.DataFrame(rows)
