from __future__ import annotations

import json

import pandas as pd

from hp.application import ppi_service
from hp.application.dataset_service import prm_propensity
from hp.application.engine import ml_common as mc
from hp.application.engine.context import MAPPING_FILE, OUTCOME_FILE, EngineContext
from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.ml import discount_arms, sku_propensity, uplift_model
from hp.domain.targeting import sku_personal

DEFAULTS = {"enabled": True, "horizon_days": 14, "train_origins": 3, "origin_step_days": 28, "max_train_rows": 200000,
            "min_auc": 0.6, "p_min": 0.1, "p_max": 0.7, "uplift_min_per_arm": 200, "uplift_explore_share": 0.1,
            "net_clip_quantile": 0.99, "discounts": [5, 10, 15], "bandit_floor": 0.1, "bandit_rounds": 3,
            "challenger_share": 0.2, "train_non_app_permille": 0}
NAMES = {1: "Fase 1 · model peluang beli", 2: "Fase 2 · model uplift", 3: "Fase 3 · bandit diskon"}
HARD_STOPS = mc.HARD_STOPS
CAT = sku_personal.CATEGORY
target_phase = mc.target_phase
discount_history = mc.discount_history
_CACHE: dict = {}


def rules(gov: dict, cfg: dict | None = None) -> dict:
    r = {**DEFAULTS, **(gov.get("prm_ml") or {}), "ppi": ppi_service.rules(gov)}
    if cfg:
        t, e = cfg["targeting"], cfg["eligibility"]
        r.update({"shrink_k": float(t["interval_shrinkage_k"]), "lookback_days": int(t["affinity_lookback_days"]),
                  "min_sku_days": int(e.get("min_sku_days", sku_personal.MIN_SKU_DAYS))})
    return r


def applies(ctx: EngineContext) -> bool:
    return sku_personal.is_sku(ctx.base_cfg) and bool(rules(ctx.gov)["enabled"])


def completed(ctx: EngineContext) -> list[dict]:
    return mc.completed(ctx, CAT)


def champion(ctx: EngineContext) -> dict | None:
    return mc.champion(ctx, CAT)


def uplift_frame(ctx: EngineContext, lines: pd.DataFrame, done: list[dict], r: dict) -> pd.DataFrame:
    parts = []
    for e in done:
        lr = e["learning"]
        out = ctx.storage.read_frame(lr["outcomes_run"], OUTCOME_FILE)
        mp = ctx.storage.read_frame(lr["plan_dir"], MAPPING_FILE, dtype={"account_id": "string", "sku": "string"})
        d = out.merge(mp[["account_pid", "account_id", "sku"]], on="account_pid")
        t0s = lr.get("t0") or {}
        for cohort, g in d.groupby("cohort"):
            t0 = t0s.get(str(int(cohort))) or e["registered_at"]
            fav = sku_personal.favorite(lines, t0, r["lookback_days"], r["shrink_k"])
            fav = fav.assign(account_id=fav["account_id"].astype(str), sku=fav["sku"].astype(str))
            pairs = g[["account_id", "sku"]].astype(str)
            fav = fav.merge(pairs, on=["account_id", "sku"])
            if fav.empty:
                continue
            x = sku_propensity.features(lines, fav, t0, r["lookback_days"])
            y = g.assign(account_id=g["account_id"].astype(str)).set_index("account_id")
            x["z"] = y["z_offer"].reindex(x.index).to_numpy()
            x["net"] = (y["y"] - y["k"]).reindex(x.index).to_numpy()
            parts.append(x.dropna(subset=["z", "net"]).assign(t0=str(t0)))
    if not parts:
        return pd.DataFrame(columns=sku_propensity.FEATURES + ["z", "net"])
    df = pd.concat(parts)
    q = float(r["net_clip_quantile"])
    return df.assign(net=df["net"].clip(df["net"].quantile(1 - q), df["net"].quantile(q)), z=df["z"].astype(int))


def attach(ctx: EngineContext, ds: dict, lines: pd.DataFrame, as_of, role: str = "experiment",
           cap: int | None = None) -> dict:
    if not applies(ctx):
        return ds
    r = rules(ctx.gov, ctx.base_cfg)
    done = completed(ctx)
    key = (id(lines), len(lines), str(pd.Timestamp(as_of).date()), tuple(e["experiment_id"] for e in done), cap,
           id(ds.get("products")), json.dumps(r["ppi"], sort_keys=True))
    if key not in _CACHE:
        if len(_CACHE) > 2:
            _CACHE.clear()
        _CACHE[key] = _build(ctx, lines, as_of, r, done, ds.get("train_lines"), cap, ds.get("products"))
    out = {**ds, "prm_ml": _CACHE[key]}
    sl = mc.slice_for(ctx, role, r["challenger_share"], CAT)
    if sl:
        out["prm_slice"] = sl
    return out


def _build(ctx, lines, as_of, r, done, extra=None, cap: int | None = None, products=None) -> dict:
    _, val = prm_propensity(lines, as_of, r, extra, products)
    target = min(target_phase(done), int(cap)) if cap else target_phase(done)
    info = {"rules": r, "target": target, "propensity": val, "phase": 1 if val.get("usable") else 0}
    if info["phase"] and info["target"] >= 2:
        df = ppi_service.enrich_dates(uplift_frame(ctx, lines, done, r), "t0", lines, products, r["ppi"])
        fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "uplift|fold") < 0.5).astype(int)
        cols, v = (ppi_service.uplift_best(df, sku_propensity.FEATURES, fold, int(r["uplift_min_per_arm"]), uplift_model)
                   if len(df) else (sku_propensity.FEATURES, {"ok": False, "reason": "belum ada data uji"}))
        info["uplift_validation"] = v
        if v["ok"]:
            info.update(phase=2, uplift=uplift_model.fit(df, cols), n_uplift=int(len(df)))
    if info["phase"] == 2 and info["target"] >= 3:
        info.update(phase=3, discount_shares=discount_arms.shares(discount_history(done), r["discounts"],
                                                                  r["bandit_floor"]))
    info["key"] = f"{info['phase']}|{info.get('n_uplift', 0)}|{sorted((info.get('discount_shares') or {}).items())}"
    return info


def excluded(ctx: EngineContext, ml: dict | None, ex: dict | None = None) -> dict:
    return mc.excluded(ctx, ml, CAT, ex)


def on_launch(ctx: EngineContext, ds: dict, mapping: pd.DataFrame, plan: dict, exp_id: str) -> pd.DataFrame:
    return mc.assign_discounts(ctx, ds.get("prm_ml"), mapping, plan, exp_id)


def summary(ml: dict | None) -> dict | None:
    if not ml:
        return None
    keep = ("phase", "target", "propensity", "uplift_validation", "discount_shares", "n_uplift")
    return {k: ml[k] for k in keep if k in ml}


def record_launch(ctx: EngineContext, exp_id: str, ml: dict | None) -> None:
    mc.record(ctx, exp_id, ml, CAT, float(rules(ctx.gov)["challenger_share"]))


def early_check(ctx: EngineContext, lines: pd.DataFrame, a: dict) -> dict | None:
    ml = a.get("ml") or {}
    nxt = int(ml.get("phase") or 1) + 1
    if not ml or nxt > 3 or not a.get("outcomes_run"):
        return None
    if nxt == 3:
        return {"next_phase": 3, "ok": True, "reason": "bandit diskon tidak butuh model baru; mulai setelah fase ini selesai"}
    r = rules(ctx.gov, ctx.base_cfg)
    now = {"experiment_id": a["experiment_id"], "registered_at": a["t0_c1"],
           "learning": {"outcomes_run": a["outcomes_run"], "plan_dir": a["plan_dir"], "t0": {"1": a["t0_c1"]}}}
    df = uplift_frame(ctx, lines, completed(ctx) + [now], r)
    if df.empty:
        return {"next_phase": 2, "ok": False, "reason": "belum ada data uji"}
    fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "uplift|fold") < 0.5).astype(int)
    return {"next_phase": 2, **uplift_model.validate(df, fold, int(r["uplift_min_per_arm"]))}


def report(ctx: EngineContext, df: pd.DataFrame, a: dict, lines: pd.DataFrame | None = None,
           stage: int = 2) -> list[str]:
    ml = a.get("ml")
    if not ml or not applies(ctx):
        return []
    if stage == 1 and lines is not None:
        ml["early_check"] = early_check(ctx, lines, a)
    out = ["", "## Machine learning PRM", "", f"- Fase berjalan: {NAMES.get(ml['phase'], 'aturan (model belum layak)')}."]
    p = ml.get("propensity") or {}
    if p.get("auc") is not None:
        out.append(f"- Model peluang beli: AUC {p['auc']:.3f}, Brier {p['brier']:.4f} vs dasar {p['brier_base']:.4f} "
                   f"({p['n_train']:,} baris latih, {p['n_test']:,} uji; {p.get('rows_app', 0):,} baris member App, "
                   f"{p.get('rows_non_app', 0):,} baris member non-App).")
    elif p.get("reason"):
        out.append(f"- Model peluang beli belum dipakai: {p['reason']}.")
    lines_ = mc.outcome_lines(ml, stage)
    return out + lines_ + mc.discount_table(ctx, df, a)
