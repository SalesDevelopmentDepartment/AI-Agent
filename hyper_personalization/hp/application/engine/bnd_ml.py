from __future__ import annotations

import json

import pandas as pd

from hp.application import bundle_planning, complement_planning, ppi_service
from hp.application.engine import ml_common as mc
from hp.application.engine.context import MAPPING_FILE, OUTCOME_FILE, EngineContext
from hp.application.engine.wbk_ml import treated_fn
from hp.domain.bundle import policy as bundle
from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.ml import bundle_propensity, discount_arms, uplift_model
from hp.domain.ml import return_propensity as rp
from hp.domain.ml.bundle_targeting import pair_key

DEFAULTS = {"enabled": True, "horizon_days": 14, "train_origins": 3, "origin_step_days": 28, "max_train_rows": 200000,
            "min_auc": 0.6, "p_min": 0.1, "p_max": 0.7, "uplift_min_per_arm": 200, "uplift_explore_share": 0.1,
            "net_clip_quantile": 0.99, "discounts": [5, 10, 15], "bandit_floor": 0.1, "bandit_rounds": 3,
            "challenger_share": 0.2}
NAMES = {1: "Fase 1 · model peluang beli bersama", 2: "Fase 2 · model uplift", 3: "Fase 3 · bandit diskon"}
FEATURES = bundle_propensity.FEATURES
_CACHE: dict = {}


def rules(gov: dict, cfg: dict | None = None) -> dict:
    r = {**DEFAULTS, **(gov.get("bnd_ml") or {}), "ppi": ppi_service.rules(gov)}
    if cfg:
        t = cfg["targeting"]
        r.update({"shrink_k": float(t["interval_shrinkage_k"]), "lookback_days": int(t["affinity_lookback_days"]),
                  "min_trips_365": float(cfg["eligibility"]["min_trips_365"])})
    return r


def applies(ctx: EngineContext) -> bool:
    return bundle.is_bundle(ctx.base_cfg) and bool(rules(ctx.gov)["enabled"])


def completed(ctx: EngineContext) -> list[dict]:
    return [e for e in ctx.state.get("registry", []) if e.get("anchor")
            and e.get("result") and (e.get("learning") or {}).get("outcomes_run")]


def _cats(ctx: EngineContext) -> list[str]:
    return sorted({p["category"] for p in ctx.state.get("production", [])})


def slice_for(ctx: EngineContext, role: str, share: float) -> dict | None:
    cats = _cats(ctx)
    if float(share or 0) <= 0 or not cats:
        return None
    if role == "experiment":
        return {"share": float(share), "keep": "challenger", "cats": cats}
    c = (ctx.state.get("active") or {}).get("category")
    return {"share": float(share), "keep": "champion", "cats": [c]} if c in cats else None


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
            fr = bundle_propensity.frame(lines, t0, e["anchor"], e["category"], r["shrink_k"], r["lookback_days"])
            y = g.assign(account_id=g["account_id"].astype(str)).drop_duplicates("account_id").set_index("account_id")
            x = fr.reindex(y.index).dropna(subset=["a_interval_shrunk"])
            parts.append(x.assign(z=y["z_offer"].reindex(x.index).to_numpy(), t0=str(t0),
                                  net=(y["y"] - y["k"]).reindex(x.index).to_numpy()).dropna(subset=["z", "net"]))
    if not parts:
        return pd.DataFrame(columns=FEATURES + ["z", "net"])
    df = pd.concat(parts)
    q = float(r["net_clip_quantile"])
    return df.assign(net=df["net"].clip(df["net"].quantile(1 - q), df["net"].quantile(q)), z=df["z"].astype(int))


def pair_model(lines, extra, as_of, anchor: str, comp: str, r: dict, treated, products=None) -> tuple:
    df = ppi_service.enrich(bundle_propensity.training(lines, as_of, anchor, comp, r, treated), lines, products, as_of, r)
    n_app = len(df)
    if extra is not None and len(extra):
        more = bundle_propensity.training(extra, as_of, anchor, comp, r, treated)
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
    pairs = _pairs(ctx, lines, as_of)
    key = (id(lines), len(lines), id(extra), 0 if extra is None else len(extra), str(pd.Timestamp(as_of).date()),
           tuple(e["experiment_id"] for e in done), cap, tuple(pairs), json.dumps(r, sort_keys=True, default=str),
           id(ds.get("products")))
    if key not in _CACHE:
        if len(_CACHE) > 2:
            _CACHE.clear()
        _CACHE[key] = _build(ctx, lines, as_of, r, done, extra, cap, pairs, ds.get("products"))
    out = {**ds, "bnd_ml": _CACHE[key]}
    sl = slice_for(ctx, role, r["challenger_share"])
    if sl:
        out["bnd_slice"] = sl
    return out


def _pairs(ctx: EngineContext, lines: pd.DataFrame, as_of) -> list[tuple[str, str]]:
    got = complement_planning.candidate_pairs(lines, pd.Timestamp(as_of), ctx.gov, bundle_planning.rules(ctx.gov))
    out = [(str(p.anchor), str(p.complement)) for p in got.itertuples(index=False)]
    for p in ctx.state.get("production", []) + [ctx.state.get("active") or {}]:
        a = ((p.get("cfg") or {}).get("bundle") or {}).get("anchor")
        if a and (a, p["category"]) not in out:
            out.append((a, p["category"]))
    return out


def _build(ctx, lines, as_of, r, done, extra, cap, pairs, products=None) -> dict:
    treated = treated_fn(ctx)
    models = {}
    for a, c in pairs:
        m, v = pair_model(lines, extra, as_of, a, c, r, treated, products)
        models[pair_key(a, c)] = {"model": m, "validation": v}
    target = min(mc.target_phase(done), int(cap)) if cap else mc.target_phase(done)
    ok = any(m["model"] is not None for m in models.values())
    info = {"rules": r, "target": target, "pairs": models, "phase": 1 if ok else 0}
    if ok and target >= 2:
        df = ppi_service.enrich_dates(uplift_frame(ctx, lines, done, r), "t0", lines, products, r["ppi"])
        fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "bnd|uplift|fold") < 0.5).astype(int)
        cols, v = (ppi_service.uplift_best(df, FEATURES, fold, int(r["uplift_min_per_arm"]), uplift_model) if len(df)
                   else (FEATURES, {"ok": False, "reason": "belum ada data uji"}))
        info["uplift_validation"] = v
        if v["ok"]:
            info.update(phase=2, uplift=uplift_model.fit(df, cols), n_uplift=int(len(df)))
    if info["phase"] == 2 and target >= 3:
        info.update(phase=3, discount_shares=discount_arms.shares(mc.discount_history(done), r["discounts"],
                                                                  r["bandit_floor"]))
    usable = sorted(k for k, m in models.items() if m["model"] is not None)
    info["key"] = (f"bnd|{info['phase']}|{info.get('n_uplift', 0)}|{usable}|"
                   f"{sorted((info.get('discount_shares') or {}).items())}")
    return info


def excluded(ctx: EngineContext, ml: dict | None, ex: dict | None = None) -> dict:
    ex = ctx.state["excluded"] if ex is None else ex
    if not ml:
        return ex
    for c in sorted({e["category"] for e in completed(ctx)}):
        ex = mc.excluded(ctx, ml, c, ex)
    return ex


def on_launch(ctx: EngineContext, ds: dict, mapping: pd.DataFrame, plan: dict, exp_id: str) -> pd.DataFrame:
    return mc.assign_discounts(ctx, ds.get("bnd_ml"), mapping, plan, exp_id)


def summary(ml: dict | None, cfg: dict | None = None) -> dict | None:
    if not ml:
        return None
    keep = ("phase", "target", "uplift_validation", "discount_shares", "n_uplift")
    out = {k: ml[k] for k in keep if k in ml}
    if cfg and bundle.is_bundle(cfg):
        k = pair_key(bundle.anchor_of(cfg), cfg["offer"]["category"])
        m = (ml.get("pairs") or {}).get(k) or {}
        out.update(pair=k, propensity=m.get("validation") or {"reason": "pasangan belum dilatih"})
        if m.get("model") is None:
            out["phase"] = 0
    return out


def record_launch(ctx: EngineContext, exp_id: str, ml: dict | None) -> None:
    e = next((x for x in ctx.state.get("registry", []) if x["experiment_id"] == exp_id), None)
    a = ctx.state.get("active") or {}
    if e is not None and bundle.is_bundle(a.get("cfg") or {}):
        e["anchor"] = bundle.anchor_of(a["cfg"])
    if not ml:
        return
    if e is not None:
        e["ml_phase"] = int((a.get("ml") or {}).get("phase") or 0) or 1
    champ = next((p for p in ctx.state.get("production", []) if p.get("category") == a.get("category")), None)
    if champ is not None and a.get("ml") is not None:
        a["ml"]["challenger_of"] = champ["experiment_id"]
        a["ml"]["challenger_share"] = float(rules(ctx.gov)["challenger_share"])


def early_check(ctx: EngineContext, lines: pd.DataFrame, a: dict) -> dict | None:
    ml = a.get("ml") or {}
    nxt = int(ml.get("phase") or 1) + 1
    if not ml or nxt > 3 or not a.get("outcomes_run"):
        return None
    if nxt == 3:
        return {"next_phase": 3, "ok": True, "reason": "bandit diskon tidak butuh model baru; mulai setelah fase ini selesai"}
    r = rules(ctx.gov, ctx.base_cfg)
    now = {"experiment_id": a["experiment_id"], "registered_at": a["t0_c1"], "category": a["category"],
           "anchor": bundle.anchor_of(a["cfg"]),
           "learning": {"outcomes_run": a["outcomes_run"], "plan_dir": a["plan_dir"], "t0": {"1": a["t0_c1"]}}}
    df = uplift_frame(ctx, lines, completed(ctx) + [now], r)
    if df.empty:
        return {"next_phase": 2, "ok": False, "reason": "belum ada data uji"}
    fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "bnd|uplift|fold") < 0.5).astype(int)
    return {"next_phase": 2, **uplift_model.validate(df, fold, int(r["uplift_min_per_arm"]), FEATURES)}


def report(ctx: EngineContext, df: pd.DataFrame, a: dict, lines: pd.DataFrame | None = None,
           stage: int = 2) -> list[str]:
    ml = a.get("ml")
    if not ml or not applies(ctx) or not bundle.is_bundle(a.get("cfg") or {}):
        return []
    if stage == 1 and lines is not None:
        ml["early_check"] = early_check(ctx, lines, a)
    out = ["", "## Machine learning BND", "", f"- Fase berjalan: {NAMES.get(ml['phase'], 'aturan (model belum layak)')}."]
    v = ml.get("propensity") or {}
    pair = (ml.get("pair") or "").replace("|", " + ")
    if v.get("auc") is not None:
        out.append(f"- Model peluang beli bersama {pair} dalam 14 hari tanpa offer: AUC {v['auc']:.3f}, Brier "
                   f"{v['brier']:.4f} vs dasar {v['brier_base']:.4f} ({v['n_train']:,} baris latih, {v['n_test']:,} uji); "
                   f"rata-rata peluang {v['base_rate']:.1%}.")
        r = rules(ctx.gov)
        out.append(f"- Member dengan peluang di bawah {float(r['p_min']):.0%} (tidak akan memakai voucher) atau di atas "
                   f"{float(r['p_max']):.0%} (sudah membeli bersama tanpa diskon) tidak ditawari.")
    elif v.get("reason"):
        out.append(f"- Model peluang beli bersama {pair} belum dipakai: {v['reason']}; target memakai aturan.")
    return out + mc.outcome_lines(ml, stage) + mc.discount_table(ctx, df, a)
