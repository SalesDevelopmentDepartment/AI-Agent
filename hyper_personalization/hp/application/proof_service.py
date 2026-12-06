from __future__ import annotations

import math
from collections import Counter

import numpy as np
import pandas as pd

from hp.application.planners import planner_for
from hp.application.dataset_service import build_outcomes, build_targeting
from hp.application.simulation_service import simulate
from hp.domain.experiment.decision import decide
from hp.domain.experiment.estimation import estimate
from hp.domain.experiment.randomization import assign, hmac_uniform
from hp.domain.offer.payloads import voucher_id
from hp.domain.simulation import members, response

STRATEGIES = ("tanpa_promo", "massal", "acak", "target_tanpa_uji", "mesin")
OUTCOME_DAYS_MAX = 70


def latest_start(lines: pd.DataFrame, treatment_days: int, post_max: int = 56) -> pd.Timestamp:
    end = lines["date"].max() + pd.Timedelta(days=1)
    return end - pd.Timedelta(days=2 * (treatment_days + post_max))


def starts(lines: pd.DataFrame, treatment_days: int, every_days: int, n: int) -> list[pd.Timestamp]:
    last = latest_start(lines, treatment_days)
    return sorted(last - pd.Timedelta(days=every_days * i) for i in range(n))


def _pay(ids: pd.Series, cfg: dict, exp_id: str, t0, days: int, skus: pd.DataFrame | None = None) -> pd.DataFrame:
    t0 = pd.Timestamp(t0)
    o = cfg["offer"]
    out = pd.DataFrame({"account_id": ids.astype(str).to_numpy(),
                        "voucher_id": [voucher_id(exp_id, a, 0) for a in ids.astype(str)],
                        "experiment_id": exp_id, "category": o["category"], "discount_pct": float(o["discount_pct"]),
                        "max_units": o["max_units_per_voucher"], "valid_from": str(t0.date()),
                        "valid_to": str((t0 + pd.Timedelta(days=days - 1)).date())})
    if skus is not None:
        s = skus.set_index(skus["account_id"].astype(str))
        out["sku"] = out["account_id"].map(s["sku"].astype(str)).to_numpy()
        out["category"] = out["account_id"].map(s["sku_category"].astype(str)).to_numpy()
    if o.get("max_discount_rp"):
        out["max_discount_rp"] = float(o["max_discount_rp"])
    for k in ("bundle_with", "benefit"):
        if o.get(k):
            out[k] = o[k]
    return out


def gate_verdict(plan: dict, gov: dict) -> dict | None:
    t = plan.get("candidates")
    if not isinstance(t, pd.DataFrame) or t.empty or "upper_bound_ratio" not in t:
        return None
    thr = float(gov["min_plausible_effect_to_mde"])
    chosen = t[t["category"] == plan.get("category")]
    if "discount_pct" in t and plan.get("cfg"):
        chosen = chosen[chosen["discount_pct"] == plan["cfg"]["offer"]["discount_pct"]]
    if chosen.empty:
        return None
    row = chosen.iloc[0]
    ok = t[(t["status"] == "layak") & (t["upper_bound_ratio"] >= thr)]
    best = ok.sort_values("detectability_ratio", ascending=False).iloc[0] if len(ok) else None
    passed = bool(row["upper_bound_ratio"] >= thr)
    return {"upper_bound": float(row["upper_bound"]), "upper_bound_ratio": float(row["upper_bound_ratio"]),
            "mde": float(row["MDE_theta_H"]), "pass": passed,
            "alternative": None if passed or best is None else str(best["category"])}


def prepare_start(ds, lines, base_cfg, gov, secret: bytes, t0) -> dict:
    t0 = pd.Timestamp(t0)
    hist = lines[lines["date"] < t0]
    plan = planner_for(base_cfg).plan_cycle(ds, hist, base_cfg, {**gov, "upper_bound_gate": False}, t0, secret,
                                            {}, [])
    if plan["status"] != "GO":
        return {"t0": str(t0.date()), "status": plan["status"], "reasons": plan.get("reasons", [])}
    gate = gate_verdict(plan, gov) if gov.get("upper_bound_gate", True) else None
    cfg = plan["cfg"]
    exp_id = f"{cfg['experiment_id']}-SIM-{t0:%Y%m%d}"
    cfg["experiment_id"] = exp_id
    scored, meta = build_targeting(ds, hist, cfg, t0, secret)
    e = scored[scored["eligible"]].reset_index(drop=True)
    unit = cfg.get("randomization_unit", "account_id")
    asg = assign(e, cfg["design"]["selected"], exp_id, secret, meta["policy_version"], str(t0.date()), unit_col=unit)
    asg["cohort"] = np.where(hmac_uniform(e[unit].astype(str).to_numpy(), secret, f"{exp_id}|cohort") < 0.5, 1, 2)
    asg["account_id"] = e["account_id"].astype(str).to_numpy()
    T, post = cfg["windows"]["treatment_days"], meta["derived_post_days"]
    t0_c2 = t0 + pd.Timedelta(days=T + post)
    end = lines["date"].max() + pd.Timedelta(days=1)
    real = {c: build_outcomes(lines, asg[asg["cohort"] == c], cfg, t, post, secret).reset_index(drop=True)
            for c, t in ((1, t0), (2, t0_c2))}
    skus = e[["account_id", "sku", "sku_category"]] if "sku" in e else None
    v_all = members.voucher_frame(_pay(asg["account_id"], cfg, exp_id, t0, T, skus), lines, end)
    c2 = asg.loc[asg["cohort"] == 2, "account_id"]
    v_c2 = members.voucher_frame(_pay(c2, cfg, exp_id, t0_c2, T, skus), lines, end)
    return {"t0": str(t0.date()), "status": "GO", "category": plan["category"], "cfg": cfg, "asg": asg,
            "real": real, "v_all": v_all, "v_c2": v_c2, "post_days": post, "treatment_days": T,
            "t0_c2": t0_c2, "c1_end": t0_c2, "c2_end": t0_c2 + pd.Timedelta(days=T + post),
            "covers_stage2": bool(t0_c2 + pd.Timedelta(days=T + post) <= end), "face_value": plan["face_value_max"],
            "discount_pct": cfg["offer"]["discount_pct"], "design": plan["design_row"]["design"], "gate": gate}


def _decide(p: dict, frames: dict, delta: dict) -> tuple[str, int]:
    an = p["cfg"]["analysis"]
    dfs = {}
    for c in (1, 2):
        f = frames[c].copy()
        f["y"] = f["y"].to_numpy(float) + f["z_offer"].to_numpy(float) * delta[c]
        dfs[c] = f
    args = (an["hurdle_per_account"], an["target_ci_halfwidth"])
    mei = an.get("min_effect_of_interest")
    r1 = estimate(dfs[1], an["alpha"], 2, 1, an.get("winsor_cap"), 0)
    d1 = decide(r1["primary"], *args, [], 1, 2, mei)["code"]
    if d1 == "STOP_EARLY_EFFICACY":
        return decide(r1["primary"], *args, [], 2, 2, mei)["code"], 1
    if d1 == "STOP_EARLY_HARM":
        return "STOP_NEGATIVE", 1
    if not p["covers_stage2"]:
        return decide(r1["primary"], *args, [], 2, 2, mei)["code"], 1
    r2 = estimate(pd.concat([dfs[1], dfs[2]], ignore_index=True), an["alpha"], 2, 2, an.get("winsor_cap"), 0)
    return decide(r2["primary"], *args, [], 2, 2, mei)["code"], 2


def _shuffled(frame: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    f = frame.copy()
    z = f["z_offer"].to_numpy().copy()
    for s in (0, 1):
        idx = np.flatnonzero(f["s_flag"].to_numpy(int) == s)
        z[idx] = rng.permutation(z[idx])
    f["z_offer"] = z
    return f


def operating(p: dict, seeds: int, seed: int, multiples=(0.0, 0.5, 1.0, 2.0)) -> list[dict]:
    mei = float(p["cfg"]["analysis"].get("min_effect_of_interest") or 0.0)
    counts = {m: Counter() for m in multiples}
    for k in range(seeds):
        rng = np.random.default_rng([seed, k, 7])
        frames = {c: _shuffled(p["real"][c], rng) for c in (1, 2)}
        for m in multiples:
            delta = {c: m * mei * (frames[c]["s_flag"].to_numpy(int) == 1) for c in (1, 2)}
            counts[m][_decide(p, frames, delta)[0]] += 1
    return [{"multiple": m, "effect_rp": m * mei,
             "scale": counts[m]["SCALE_UP_CONTROLLED"] / seeds,
             "stop": (counts[m]["STOP_NEGATIVE"] + counts[m]["STOP_NEGLIGIBLE"]) / seeds,
             "decisions": {k: v / seeds for k, v in counts[m].items()}} for m in multiples]


def _rollouts(t0, since, horizon_days: int, every: int) -> int:
    left = (pd.Timestamp(t0) + pd.Timedelta(days=horizon_days) - pd.Timestamp(since)).days
    return max(int(math.ceil(left / every)), 0)


def run_start(p: dict, calibration: dict, scenario: dict, seeds: int, seed: int, horizon_days: int,
              holdout_share: float) -> dict:
    asg = p["asg"]
    pos = pd.Series(np.arange(len(p["v_all"])), index=p["v_all"]["account_id"].astype(str))
    c2_pos = pd.Series(np.arange(len(p["v_c2"])), index=p["v_c2"]["account_id"].astype(str))
    frames = {c: p["real"][c] for c in (1, 2)}
    ids = {c: asg.loc[asg["cohort"] == c, "account_id"].to_numpy() for c in (1, 2)}
    s1 = asg["s_flag"].to_numpy(int) == 1
    n_target = int(s1.sum())
    T = p["treatment_days"]
    n_mass = _rollouts(p["t0"], p["t0"], horizon_days, T)
    rows, decisions = [], Counter()
    for k in range(seeds):
        rng = np.random.default_rng([seed, k])
        o_all = simulate(p["v_all"], calibration, scenario, response.random_draws(len(p["v_all"]), rng))
        o_c2 = simulate(p["v_c2"], calibration, scenario, response.random_draws(len(p["v_c2"]), rng))
        d_all, disc_all = o_all["contribution_delta"].to_numpy(float), o_all["discount_rp"].to_numpy(float)
        d_c2, disc_c2 = o_c2["contribution_delta"].to_numpy(float), o_c2["discount_rp"].to_numpy(float)
        delta = {1: d_all[pos[ids[1]].to_numpy()], 2: d_c2[c2_pos[ids[2]].to_numpy()]}
        code, stage = _decide(p, frames, delta)
        decisions[code] += 1
        z = {c: frames[c]["z_offer"].to_numpy(int) == 1 for c in (1, 2)}
        exp_value = float(delta[1][z[1]].sum() + (delta[2][z[2]].sum() if stage == 2 else 0.0))
        exp_disc = float(disc_all[pos[ids[1]].to_numpy()][z[1]].sum()
                         + (disc_c2[c2_pos[ids[2]].to_numpy()][z[2]].sum() if stage == 2 else 0.0))
        target = d_all[pos[asg.loc[s1, "account_id"]].to_numpy()]
        target_disc = disc_all[pos[asg.loc[s1, "account_id"]].to_numpy()]
        decided_on = p["c1_end"] if stage == 1 else p["c2_end"]
        n_prod = _rollouts(p["t0"], decided_on, horizon_days, T) if code == "SCALE_UP_CONTROLLED" else 0
        share = 1 - holdout_share
        rows.append({
            "seed": k, "decision": code, "stage": stage, "true_theta": float(target.mean()) if n_target else 0.0,
            "mei": float(p["cfg"]["analysis"].get("min_effect_of_interest") or 0.0),
            "true_all": float(d_all.mean()),
            "value": {"tanpa_promo": 0.0, "massal": float(d_all.sum()) * n_mass,
                      "acak": float(d_all.mean()) * n_target * share * n_mass,
                      "target_tanpa_uji": float(target.sum()) * share * n_mass,
                      "mesin": exp_value + float(target.sum()) * share * n_prod},
            "discount": {"tanpa_promo": 0.0, "massal": float(disc_all.sum()) * n_mass,
                         "acak": float(disc_all.mean()) * n_target * share * n_mass,
                         "target_tanpa_uji": float(target_disc.sum()) * share * n_mass,
                         "mesin": exp_disc + float(target_disc.sum()) * share * n_prod},
            "funnel": {"viewed": int(o_all["viewed"].sum()), "redeemed": int(o_all["redeemed"].sum()),
                       "incremental": int(o_all["incremental"].sum()), "subsidized": int(o_all["subsidized"].sum())}})
    return {"t0": p["t0"], "category": p["category"], "discount_pct": p["discount_pct"], "design": p["design"],
            "n_eligible": int(len(asg)), "n_target": n_target, "rollouts_massal": n_mass,
            "covers_stage2": p["covers_stage2"], "decisions": dict(decisions), "rows": rows}


def _pct(values, q) -> float:
    return float(np.quantile(np.asarray(values, dtype=float), q)) if len(values) else 0.0


def aggregate(per_start: list[dict]) -> dict:
    rows = [r for s in per_start for r in s["rows"]]
    if not rows:
        return {"n": 0}
    n = len(rows)
    truth = float(np.mean([r["true_theta"] for r in rows]))
    scale = [r["decision"] == "SCALE_UP_CONTROLLED" for r in rows]
    worth = [r["true_theta"] >= r["mei"] > 0 for r in rows]
    harmful = [r["true_theta"] <= 0 for r in rows]
    strat = {}
    for s in STRATEGIES:
        v = [r["value"][s] for r in rows]
        d = [r["discount"][s] for r in rows]
        strat[s] = {"mean": float(np.mean(v)), "p05": _pct(v, 0.05), "p95": _pct(v, 0.95),
                    "discount": float(np.mean(d)), "prob_loss": float(np.mean([x < 0 for x in v]))}
    best = [max(STRATEGIES, key=lambda s: r["value"][s]) for r in rows]
    return {"n": n, "true_theta_mean": truth, "true_all_mean": float(np.mean([r["true_all"] for r in rows])),
            "share_worth_scaling": float(np.mean(worth)),
            "decisions": {k: v / n for k, v in Counter(r["decision"] for r in rows).items()},
            "scale_when_worth": float(np.mean([s for s, w in zip(scale, worth) if w])) if any(worth) else None,
            "share_harmful": float(np.mean(harmful)),
            "scale_when_harmful": float(np.mean([s for s, h in zip(scale, harmful) if h])) if any(harmful) else None,
            "strategies": strat, "machine_beats_mass": float(np.mean([r["value"]["mesin"] >= r["value"]["massal"]
                                                                       for r in rows])),
            "best_strategy_share": {s: best.count(s) / n for s in STRATEGIES},
            "funnel": {k: float(np.mean([r["funnel"][k] for r in rows])) for k in rows[0]["funnel"]}}


def run(ds, lines, base_cfg: dict, gov: dict, secret: bytes, sim_cfg: dict, calibration: dict,
        start_dates: list, on_progress=None) -> dict:
    pc = sim_cfg["proof"]
    seeds, horizon = int(pc["seeds"]), int(pc["horizon_days"])
    share = float(gov.get("global_holdout_share") or 0.0)
    prepared = []
    for t0 in start_dates:
        p = prepare_start(ds, lines, base_cfg, gov, secret, t0)
        prepared.append(p)
        if on_progress:
            on_progress(f"mulai {p['t0']}: {p['status']} {p.get('category', '')}")
    detect = [{"t0": p["t0"], "category": p["category"], "rows": operating(p, seeds, int(sim_cfg["seed"]) + j)}
              for j, p in enumerate(prepared) if p["status"] == "GO"]
    if on_progress:
        on_progress("uji deteksi selesai")
    scenarios = {}
    for i, (name, sc) in enumerate(sim_cfg["scenarios"].items()):
        per = [run_start(p, calibration, sc, seeds, int(sim_cfg["seed"]) + 1000 * i + j, horizon, share)
               for j, p in enumerate(prepared) if p["status"] == "GO"]
        scenarios[name] = {"label": sc.get("label", name), "params": {k: v for k, v in sc.items() if k != "label"},
                           "aggregate": aggregate(per),
                           "per_start": [{k: v for k, v in s.items() if k != "rows"} for s in per]}
        if on_progress:
            on_progress(f"skenario {name} selesai")
    info = [{k: v for k, v in p.items() if k in ("t0", "status", "reasons", "category", "discount_pct", "design",
                                                 "covers_stage2", "gate")}
            | ({"n_eligible": int(len(p["asg"])), "n_target": int((p["asg"]["s_flag"] == 1).sum())}
               if p["status"] == "GO" else {}) for p in prepared]
    return {"label": "SIMULASI", "data_through": str(lines["date"].max().date()), "seeds": seeds,
            "horizon_days": horizon, "starts": info, "detection": detect, "scenarios": scenarios,
            "calibration": calibration}
