from __future__ import annotations

import json

import pandas as pd

from hp.application import ppi_service
from hp.application.dataset_service import prm_propensity
from hp.application.engine import ml_common as mc
from hp.application.engine import prm_ml
from hp.application.engine.context import MAPPING_FILE, OUTCOME_FILE, EngineContext
from hp.application.engine.wbk_ml import treated_fn
from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.ml import discount_arms, drift_risk, return_propensity, uplift_model
from hp.domain.targeting import loyalty_sku

DEFAULTS = {"enabled": True, "horizon_days": 90, "train_origins": 3, "origin_step_days": 28, "max_train_rows": 200000,
            "min_auc": 0.6, "risk_ratio": 0.5, "min_lapse_days": 30, "max_lapse_days": 180, "min_lapse_ratio": 1.5,
            "uplift_min_per_arm": 200, "uplift_explore_share": 0.1, "net_clip_quantile": 0.99, "points": [3, 5],
            "bandit_floor": 0.1, "bandit_rounds": 3, "challenger_share": 0.2}
NAMES = {1: "Fase 1 · peluang beli PRM + risiko menjauh", 2: "Fase 2 · model uplift", 3: "Fase 3 · bandit poin"}
CAT = loyalty_sku.CATEGORY
_CACHE: dict = {}


def rules(gov: dict, cfg: dict | None = None) -> dict:
    r = {**DEFAULTS, **(gov.get("loy_ml") or {}), "ppi": ppi_service.rules(gov)}
    r["discounts"] = list(r["points"])
    if cfg:
        prm = prm_ml.rules(gov, cfg)
        r.update({"shrink_k": prm["shrink_k"], "lookback_days": prm["lookback_days"], "min_sku_days": prm["min_sku_days"],
                  "p_sure": float(prm["p_max"]), "min_trips_365": cfg["eligibility"]["min_trips_365"], "prm": prm})
    return r


def applies(ctx: EngineContext) -> bool:
    return loyalty_sku.is_loyalty_sku(ctx.base_cfg) and bool(rules(ctx.gov)["enabled"])


def uplift_frame(ctx: EngineContext, lines: pd.DataFrame, done: list[dict], r: dict) -> pd.DataFrame:
    parts = []
    for e in done:
        lr = e["learning"]
        out = ctx.storage.read_frame(lr["outcomes_run"], OUTCOME_FILE)
        mp = ctx.storage.read_frame(lr["plan_dir"], MAPPING_FILE, dtype={"account_id": "string"})
        d = out.merge(mp[["account_pid", "account_id"]], on="account_pid")
        t0s = lr.get("t0") or {}
        for cohort, g in d.groupby("cohort"):
            t0 = t0s.get(str(int(cohort))) or e["registered_at"]
            fr = return_propensity.frame(lines, t0, r["shrink_k"])
            y = g.assign(account_id=g["account_id"].astype(str)).drop_duplicates("account_id").set_index("account_id")
            x = fr.reindex(y.index).dropna(subset=["interval_shrunk"])
            parts.append(x.assign(z=y["z_offer"].reindex(x.index).to_numpy(), t0=str(t0),
                                  net=(y["y"] - y["k"]).reindex(x.index).to_numpy()).dropna(subset=["z", "net"]))
    if not parts:
        return pd.DataFrame(columns=return_propensity.FEATURES + ["z", "net"])
    df = pd.concat(parts)
    q = float(r["net_clip_quantile"])
    return df.assign(net=df["net"].clip(df["net"].quantile(1 - q), df["net"].quantile(q)), z=df["z"].astype(int))


def _risk(lines, extra, as_of, r, treated, products=None) -> tuple:
    df = ppi_service.enrich(drift_risk.training(lines, as_of, r, treated), lines, products, as_of, r)
    n_app = len(df)
    if extra is not None and len(extra):
        df = pd.concat([df, ppi_service.enrich(drift_risk.training(extra, as_of, r, treated), extra, products, as_of, r)])
        if len(df) > int(r["max_train_rows"]):
            df = df.sample(int(r["max_train_rows"]), random_state=return_propensity.SEED)
    model, val = ppi_service.fit_best(df, drift_risk.FEATURES, return_propensity.fit, return_propensity.validate, r)
    val.update({"rows_app": int(n_app), "rows_non_app": int(max(len(df) - n_app, 0))})
    return model, val


def attach(ctx: EngineContext, ds: dict, lines: pd.DataFrame, as_of, role: str = "experiment",
           cap: int | None = None) -> dict:
    if not applies(ctx):
        return ds
    r = rules(ctx.gov, ctx.base_cfg)
    done = mc.completed(ctx, CAT)
    extra = ds.get("train_lines")
    key = (id(lines), len(lines), id(extra), 0 if extra is None else len(extra), str(pd.Timestamp(as_of).date()),
           tuple(e["experiment_id"] for e in done), cap, json.dumps(r, sort_keys=True, default=str), id(ds.get("products")))
    if key not in _CACHE:
        if len(_CACHE) > 2:
            _CACHE.clear()
        _CACHE[key] = _build(ctx, lines, as_of, r, done, extra, cap, ds.get("products"))
    out = {**ds, "loy_ml": _CACHE[key]}
    sl = mc.slice_for(ctx, role, r["challenger_share"], CAT)
    if sl:
        out["loy_slice"] = sl
    return out


def _build(ctx, lines, as_of, r, done, extra, cap, products=None) -> dict:
    buy, bval = prm_propensity(lines, as_of, r["prm"], extra, products)
    risk, rval = _risk(lines, extra, as_of, r, treated_fn(ctx), products)
    target = min(mc.target_phase(done), int(cap)) if cap else mc.target_phase(done)
    ok = buy is not None and risk is not None
    info = {"rules": r, "target": target, "propensity": bval, "risk": rval, "phase": 1 if ok else 0,
            "buy_model": buy, "risk_model": risk, "risk_base_rate": float(rval.get("base_rate") or 0.0)}
    info["risk_cut"] = float(r["risk_ratio"]) * info["risk_base_rate"]
    if ok and target >= 2:
        df = ppi_service.enrich_dates(uplift_frame(ctx, lines, done, r), "t0", lines, products, r["ppi"])
        fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "loy|uplift|fold") < 0.5).astype(int)
        cols, v = (ppi_service.uplift_best(df, return_propensity.FEATURES, fold, int(r["uplift_min_per_arm"]),
                                           uplift_model) if len(df)
                   else (return_propensity.FEATURES, {"ok": False, "reason": "belum ada data uji"}))
        info["uplift_validation"] = v
        if v["ok"]:
            info.update(phase=2, uplift=uplift_model.fit(df, cols), n_uplift=int(len(df)))
    if info["phase"] == 2 and target >= 3:
        info.update(phase=3, discount_shares=discount_arms.shares(mc.discount_history(done), r["discounts"],
                                                                  r["bandit_floor"]))
    info["key"] = f"loy|{info['phase']}|{info.get('n_uplift', 0)}|{sorted((info.get('discount_shares') or {}).items())}"
    return info


def excluded(ctx: EngineContext, ml: dict | None, ex: dict | None = None) -> dict:
    return mc.excluded(ctx, ml, CAT, ex)


def on_launch(ctx: EngineContext, ds: dict, mapping: pd.DataFrame, plan: dict, exp_id: str) -> pd.DataFrame:
    return mc.assign_discounts(ctx, ds.get("loy_ml"), mapping, plan, exp_id)


def summary(ml: dict | None) -> dict | None:
    if not ml:
        return None
    keep = ("phase", "target", "propensity", "risk", "risk_base_rate", "risk_cut", "uplift_validation", "discount_shares",
            "n_uplift")
    return {k: ml[k] for k in keep if k in ml}


def record_launch(ctx: EngineContext, exp_id: str, ml: dict | None) -> None:
    if ml:
        mc.record(ctx, exp_id, ml, CAT, float(rules(ctx.gov)["challenger_share"]))


def early_check(ctx: EngineContext, lines: pd.DataFrame, a: dict) -> dict | None:
    ml = a.get("ml") or {}
    nxt = int(ml.get("phase") or 1) + 1
    if not ml or nxt > 3 or not a.get("outcomes_run"):
        return None
    if nxt == 3:
        return {"next_phase": 3, "ok": True, "reason": "bandit poin tidak butuh model baru; mulai setelah fase ini selesai"}
    r = rules(ctx.gov, ctx.base_cfg)
    now = {"experiment_id": a["experiment_id"], "registered_at": a["t0_c1"],
           "learning": {"outcomes_run": a["outcomes_run"], "plan_dir": a["plan_dir"], "t0": {"1": a["t0_c1"]}}}
    df = uplift_frame(ctx, lines, mc.completed(ctx, CAT) + [now], r)
    if df.empty:
        return {"next_phase": 2, "ok": False, "reason": "belum ada data uji"}
    fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "loy|uplift|fold") < 0.5).astype(int)
    return {"next_phase": 2, **uplift_model.validate(df, fold, int(r["uplift_min_per_arm"]), return_propensity.FEATURES)}


def _model_line(name: str, v: dict) -> str | None:
    if v.get("auc") is not None:
        return (f"- {name}: AUC {v['auc']:.3f}, Brier {v['brier']:.4f} vs dasar {v['brier_base']:.4f} "
                f"({v['n_train']:,} baris latih, {v['n_test']:,} uji).")
    return f"- {name} belum dipakai: {v['reason']}." if v.get("reason") else None


def report(ctx: EngineContext, df: pd.DataFrame, a: dict, lines: pd.DataFrame | None = None,
           stage: int = 2) -> list[str]:
    ml = a.get("ml")
    if not ml or not applies(ctx):
        return []
    if stage == 1 and lines is not None:
        ml["early_check"] = early_check(ctx, lines, a)
    out = ["", "## Machine learning LOY", "", f"- Fase berjalan: {NAMES.get(ml['phase'], 'aturan (model belum layak)')}."]
    out += [x for x in (_model_line("Model peluang beli (PRM)", ml.get("propensity") or {}),
                        _model_line("Model risiko menjauh 90 hari", ml.get("risk") or {})) if x]
    if ml.get("risk_base_rate"):
        cut = float(ml.get("risk_cut") or ml["risk_base_rate"])
        out.append(f"- Rata-rata risiko menjauh {ml['risk_base_rate']:.1%}; poin hanya untuk member setia dengan risiko "
                   f">= {cut:.1%}.")
    return out + mc.outcome_lines(ml, stage) + mc.discount_table(ctx, df, a)
