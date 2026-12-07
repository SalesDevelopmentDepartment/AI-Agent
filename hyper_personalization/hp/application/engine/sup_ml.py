from __future__ import annotations

import json

import pandas as pd

from hp.application import ppi_service, supplier_planning
from hp.application.engine import ml_common as mc
from hp.application.engine.context import MAPPING_FILE, OUTCOME_FILE, EngineContext
from hp.application.engine.wbk_ml import treated_fn
from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.ml import supplier_propensity, uplift_model
from hp.domain.ml import return_propensity as rp
from hp.domain.supplier import sku_promo

DEFAULTS = {"enabled": True, "horizon_days": 14, "train_origins": 3, "origin_step_days": 28, "max_train_rows": 200000,
            "min_auc": 0.6, "p_min": 0.1, "p_max": 0.7, "uplift_min_per_arm": 200, "uplift_explore_share": 0.1,
            "net_clip_quantile": 0.99, "bandit_rounds": 0, "challenger_share": 0.2}
NAMES = {1: "Fase 1 · model peluang beli SKU promo", 2: "Fase 2 · model uplift"}
FEATURES = supplier_propensity.FEATURES
MAX_PHASE = 2
_CACHE: dict = {}


def rules(gov: dict, cfg: dict | None = None) -> dict:
    r = {**DEFAULTS, **(gov.get("sup_ml") or {}), "min_margin": float(gov.get("min_margin_after_discount", 0.0)),
         "ppi": ppi_service.rules(gov)}
    if cfg:
        t = cfg["targeting"]
        r.update({"shrink_k": float(t["interval_shrinkage_k"]), "lookback_days": int(t["affinity_lookback_days"])})
    return r


def applies(ctx: EngineContext) -> bool:
    return ctx.base_cfg.get("program") == sku_promo.PROGRAM and bool(rules(ctx.gov)["enabled"])


def completed(ctx: EngineContext) -> list[dict]:
    return [e for e in ctx.state.get("registry", []) if e.get("promo")
            and e.get("result") and (e.get("learning") or {}).get("outcomes_run")]


def slice_for(ctx: EngineContext, role: str, share: float) -> dict | None:
    cats = sorted({p["category"] for p in ctx.state.get("production", [])})
    if float(share or 0) <= 0 or not cats:
        return None
    if role == "experiment":
        return {"share": float(share), "keep": "challenger", "cats": cats}
    c = (ctx.state.get("active") or {}).get("category")
    return {"share": float(share), "keep": "champion", "cats": [c]} if c in cats else None


def _promos(ctx: EngineContext, as_of) -> list[dict]:
    got = supplier_planning.active_promos((ctx.base_cfg.get("supplier") or {}).get("promos") or [], as_of)
    out = {str(p["promo_id"]): p for p in got if sku_promo.is_sku_promo(p) and not sku_promo.is_internal(p)}
    for p in ctx.state.get("production", []) + [ctx.state.get("active") or {}]:
        spec = ((p.get("cfg") or {}).get("supplier") or {}).get("promo")
        if spec:
            out.setdefault(str(spec["promo_id"]), spec)
    return [out[k] for k in sorted(out)]


def uplift_frame(ctx: EngineContext, lines: pd.DataFrame, products: pd.DataFrame, done: list[dict],
                 r: dict) -> pd.DataFrame:
    parts = []
    for e in done:
        lr = e["learning"]
        out = ctx.storage.read_frame(lr["outcomes_run"], OUTCOME_FILE)
        mp = ctx.storage.read_frame(lr["plan_dir"], MAPPING_FILE, dtype={"account_id": "string"})
        d = out.merge(mp[["account_pid", "account_id"]], on="account_pid")
        for cohort, g in d.groupby("cohort"):
            t0 = (lr.get("t0") or {}).get(str(int(cohort))) or e["registered_at"]
            t, fr = supplier_propensity.candidates(lines, t0, e["promo"], products, r)
            if fr.empty:
                continue
            x = supplier_propensity.features(lines, fr, t, t0)
            y = g.assign(account_id=g["account_id"].astype(str)).drop_duplicates("account_id").set_index("account_id")
            x = x.reindex(y.index.intersection(x.index))
            parts.append(x.assign(z=y["z_offer"].reindex(x.index).to_numpy(), t0=str(t0),
                                  net=(y["y"] - y["k"]).reindex(x.index).to_numpy()).dropna(subset=["z", "net"]))
    if not parts:
        return pd.DataFrame(columns=FEATURES + ["z", "net"])
    df = pd.concat(parts)
    q = float(r["net_clip_quantile"])
    return df.assign(net=df["net"].clip(df["net"].quantile(1 - q), df["net"].quantile(q)), z=df["z"].astype(int))


def promo_model(lines, extra, products, as_of, promo: dict, r: dict, treated) -> tuple:
    df = ppi_service.enrich(supplier_propensity.training(lines, as_of, promo, products, r, treated), lines, products,
                            as_of, r)
    n_app = len(df)
    if extra is not None and len(extra):
        more = supplier_propensity.training(extra, as_of, promo, products, r, treated)
        df = pd.concat([df, ppi_service.enrich(more, extra, products, as_of, r)])
        if len(df) > int(r["max_train_rows"]):
            df = df.sample(int(r["max_train_rows"]), random_state=7)
    model, val = ppi_service.fit_best(df, FEATURES, rp.fit, rp.validate, r)
    val.update({"rows_app": int(n_app), "rows_non_app": int(max(len(df) - n_app, 0))})
    return model, val


def attach(ctx: EngineContext, ds: dict, lines: pd.DataFrame, as_of, role: str = "experiment",
           cap: int | None = None) -> dict:
    if not applies(ctx):
        return ds
    r = rules(ctx.gov, ctx.base_cfg)
    done = completed(ctx)
    extra = ds.get("train_lines")
    promos = _promos(ctx, as_of)
    key = (id(lines), len(lines), id(extra), 0 if extra is None else len(extra), str(pd.Timestamp(as_of).date()),
           tuple(e["experiment_id"] for e in done), cap, json.dumps(promos, sort_keys=True, default=str),
           json.dumps(r, sort_keys=True, default=str))
    if key not in _CACHE:
        if len(_CACHE) > 2:
            _CACHE.clear()
        _CACHE[key] = _build(ctx, lines, ds["products"], as_of, r, done, extra, cap, promos)
    out = {**ds, "sup_ml": _CACHE[key]}
    sl = slice_for(ctx, role, r["challenger_share"])
    if sl:
        out["sup_slice"] = sl
    return out


def _build(ctx, lines, products, as_of, r, done, extra, cap, promos) -> dict:
    treated = treated_fn(ctx)
    models = {}
    for p in promos:
        m, v = promo_model(lines, extra, products, as_of, p, r, treated)
        models[str(p["promo_id"])] = {"model": m, "validation": v}
    target = min(mc.target_phase(done), MAX_PHASE, int(cap) if cap else MAX_PHASE)
    ok = any(m["model"] is not None for m in models.values())
    info = {"rules": r, "target": target, "promos": models, "phase": 1 if ok else 0}
    if ok and target >= 2:
        df = ppi_service.enrich_dates(uplift_frame(ctx, lines, products, done, r), "t0", lines, products, r["ppi"])
        fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "sup|uplift|fold") < 0.5).astype(int)
        cols, v = (ppi_service.uplift_best(df, FEATURES, fold, int(r["uplift_min_per_arm"]), uplift_model) if len(df)
                   else (FEATURES, {"ok": False, "reason": "belum ada data uji"}))
        info["uplift_validation"] = v
        if v["ok"]:
            info.update(phase=2, uplift=uplift_model.fit(df, cols), n_uplift=int(len(df)))
    usable = sorted(k for k, m in models.items() if m["model"] is not None)
    info["key"] = f"sup|{info['phase']}|{info.get('n_uplift', 0)}|{usable}"
    return info


def excluded(ctx: EngineContext, ml: dict | None, ex: dict | None = None) -> dict:
    ex = ctx.state["excluded"] if ex is None else ex
    if not ml:
        return ex
    for c in sorted({e["category"] for e in completed(ctx)}):
        ex = mc.excluded(ctx, ml, c, ex)
    return ex


def on_launch(ctx: EngineContext, ds: dict, mapping: pd.DataFrame, plan: dict, exp_id: str) -> pd.DataFrame:
    return mapping


def summary(ml: dict | None, cfg: dict | None = None) -> dict | None:
    if not ml:
        return None
    out = {k: ml[k] for k in ("phase", "target", "uplift_validation", "n_uplift") if k in ml}
    spec = ((cfg or {}).get("supplier") or {}).get("promo") if cfg and sku_promo.is_supplier_sku(cfg) else None
    if spec:
        m = (ml.get("promos") or {}).get(str(spec["promo_id"])) or {}
        out.update(promo=str(spec["promo_id"]), propensity=m.get("validation") or {"reason": "promo belum dilatih"})
        if m.get("model") is None:
            out["phase"] = 0
    return out


def record_launch(ctx: EngineContext, exp_id: str, ml: dict | None) -> None:
    e = next((x for x in ctx.state.get("registry", []) if x["experiment_id"] == exp_id), None)
    a = ctx.state.get("active") or {}
    spec = ((a.get("cfg") or {}).get("supplier") or {}).get("promo")
    if e is not None and spec:
        e["promo"] = spec
    if not ml:
        return
    if e is not None:
        e["ml_phase"] = int((a.get("ml") or {}).get("phase") or 0) or 1
    champ = next((p for p in ctx.state.get("production", []) if p.get("category") == a.get("category")), None)
    if champ is not None and a.get("ml") is not None:
        a["ml"]["challenger_of"] = champ["experiment_id"]
        a["ml"]["challenger_share"] = float(rules(ctx.gov)["challenger_share"])


def early_check(ctx: EngineContext, ds_products: pd.DataFrame | None, lines: pd.DataFrame, a: dict) -> dict | None:
    ml = a.get("ml") or {}
    if not ml or int(ml.get("phase") or 1) + 1 > MAX_PHASE or not a.get("outcomes_run") or ds_products is None:
        return None
    r = rules(ctx.gov, ctx.base_cfg)
    now = {"experiment_id": a["experiment_id"], "registered_at": a["t0_c1"], "category": a["category"],
           "promo": a["cfg"]["supplier"]["promo"],
           "learning": {"outcomes_run": a["outcomes_run"], "plan_dir": a["plan_dir"], "t0": {"1": a["t0_c1"]}}}
    df = uplift_frame(ctx, lines, ds_products, completed(ctx) + [now], r)
    if df.empty:
        return {"next_phase": 2, "ok": False, "reason": "belum ada data uji"}
    fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "sup|uplift|fold") < 0.5).astype(int)
    return {"next_phase": 2, **uplift_model.validate(df, fold, int(r["uplift_min_per_arm"]), FEATURES)}


def report(ctx: EngineContext, ds: dict | None, df: pd.DataFrame, a: dict, lines: pd.DataFrame | None = None,
           stage: int = 2) -> list[str]:
    ml = a.get("ml")
    if not ml or not applies(ctx) or not sku_promo.is_supplier_sku(a.get("cfg") or {}):
        return []
    if stage == 1 and lines is not None:
        ml["early_check"] = early_check(ctx, (ds or {}).get("products"), lines, a)
    out = ["", "## Machine learning SUP", "", f"- Fase berjalan: {NAMES.get(ml['phase'], 'aturan (model belum layak)')}."]
    v = ml.get("propensity") or {}
    if v.get("auc") is not None:
        r = rules(ctx.gov)
        out += [f"- Model peluang beli SKU promo {ml.get('promo')} dalam 14 hari tanpa offer: AUC {v['auc']:.3f}, Brier "
                f"{v['brier']:.4f} vs dasar {v['brier_base']:.4f} ({v['n_train']:,} baris latih, {v['n_test']:,} uji).",
                f"- Member dengan peluang di bawah {float(r['p_min']):.0%} atau di atas {float(r['p_max']):.0%} tidak "
                "ditawari, walaupun diskonnya didanai supplier."]
    elif v.get("reason"):
        out.append(f"- Model peluang beli SKU promo belum dipakai: {v['reason']}; target memakai aturan.")
    return out + mc.outcome_lines(ml, stage)
