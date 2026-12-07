from __future__ import annotations

import json

import pandas as pd

from hp.application.engine import contact_policy
from hp.application import ppi_service
from hp.application.engine import ml_common as mc
from hp.application.engine.context import MAPPING_FILE, OUTCOME_FILE, EngineContext
from hp.domain.experiment.estimation import stratum_effect
from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.ml import discount_arms, return_propensity, return_timing, uplift_model
from hp.domain.winback import policy as winback

TIMING = {"enabled": True, "wake_share": 0.10, "wake_min": 500, "sleep_share": 0.07, "sleep_cycles": 2,
          "cv_max": 0.5, "min_gaps": 5, "period_days": 14, "origins": 8, "step_days": 14, "drop_ratio": 0.5,
          "min_auc": 0.6, "challenger_share": 0.2}
DEFAULTS = {"enabled": True, "horizon_days": 60, "train_origins": 3, "origin_step_days": 28, "max_train_rows": 200000,
            "min_auc": 0.6, "p_min": 0.1, "p_max": 0.7, "uplift_min_per_arm": 200, "uplift_explore_share": 0.1,
            "net_clip_quantile": 0.99, "discounts": [10, 15], "bandit_floor": 0.1, "bandit_rounds": 3,
            "challenger_share": 0.2, "timing": TIMING}
NAMES = {1: "Fase 1 · model peluang kembali", 2: "Fase 2 · model uplift", 3: "Fase 3 · bandit diskon"}
CAT = winback.ALL_CATEGORY
SURVIVAL, RULE = "survival", "aturan"
Z95 = 1.96
_CACHE: dict = {}


def rules(gov: dict, cfg: dict | None = None) -> dict:
    g = gov.get("wbk_ml") or {}
    r = {**DEFAULTS, **g, "timing": {**TIMING, **(g.get("timing") or {})}, "ppi": ppi_service.rules(gov)}
    if cfg:
        e = cfg["eligibility"]
        common = {"shrink_k": float(cfg["targeting"]["interval_shrinkage_k"]), "min_trips_365": e["min_trips_365"],
                  "min_lapse_days": e["min_lapse_days"], "max_lapse_days": e["max_lapse_days"],
                  "min_lapse_ratio": e.get("min_lapse_ratio") or 1.5}
        r.update(common)
        r["timing"].update({**common, "max_train_rows": r["max_train_rows"]})
    return r


def applies(ctx: EngineContext) -> bool:
    return (winback.is_winback(ctx.base_cfg) and ctx.base_cfg["eligibility"].get("min_lapse_ratio") is not None
            and bool(rules(ctx.gov)["enabled"]))


def treated_fn(ctx: EngineContext):
    off = contact_policy.offers(ctx)
    if off.empty:
        return lambda since, until: set()
    s, e = pd.to_datetime(off["start"]), pd.to_datetime(off["end"])
    ids = off["account_id"].astype(str)
    return lambda since, until: set(ids[(s < pd.Timestamp(until)) & (e > pd.Timestamp(since))])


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


def _lines_for(lines: pd.DataFrame, extra) -> pd.DataFrame:
    return pd.concat([lines, extra], ignore_index=True) if extra is not None and len(extra) else lines


def _propensity(lines, extra, as_of, r, treated, products=None) -> tuple:
    df = ppi_service.enrich(return_propensity.training(lines, as_of, r, treated), lines, products, as_of, r)
    n_app = len(df)
    if extra is not None and len(extra):
        more = ppi_service.enrich(return_propensity.training(extra, as_of, r, treated), extra, products, as_of, r)
        df = pd.concat([df, more])
        if len(df) > int(r["max_train_rows"]):
            df = df.sample(int(r["max_train_rows"]), random_state=return_propensity.SEED)
    model, val = ppi_service.fit_best(df, return_propensity.FEATURES, return_propensity.fit, return_propensity.validate, r)
    val.update({"rows_app": int(n_app), "rows_non_app": int(max(len(df) - n_app, 0))})
    return model, val


def regular_share(lines: pd.DataFrame, as_of, r: dict) -> tuple[float, int]:
    fr = return_propensity.frame(lines, as_of, r["shrink_k"])
    tgt = fr[return_propensity.lapsed(fr, r)]
    n = int(return_timing.regular(tgt, r["timing"]).sum())
    return (n / len(tgt) if len(tgt) else 0.0), n


def _timing(ctx, lines, extra, as_of, r, treated) -> dict:
    t = r["timing"]
    if not t["enabled"]:
        return {"awake": False, "reason": "dimatikan"}
    share, n = regular_share(lines, as_of, r)
    st = return_timing.gate((ctx.state.get("wbk_ml") or {}).get("timing"), share, n, t)
    if not st["awake"]:
        return st
    df = return_timing.training(_lines_for(lines, extra), as_of, t, treated)
    v = return_timing.validate(df, t["min_auc"])
    st["validation"] = v
    if not v.get("ok"):
        return {**st, "used": False}
    adopted = bool((ctx.state.get("wbk_ml") or {}).get("timing_adopted"))
    return {**st, "used": True, "model": return_timing.fit(df), "share_members": 1.0 if adopted else t["challenger_share"],
            "adopted": adopted}


def attach(ctx: EngineContext, ds: dict, lines: pd.DataFrame, as_of, role: str = "experiment",
           cap: int | None = None) -> dict:
    if not applies(ctx):
        return ds
    r = rules(ctx.gov, ctx.base_cfg)
    done = mc.completed(ctx, CAT)
    extra = ds.get("train_lines")
    key = (id(lines), len(lines), id(extra), 0 if extra is None else len(extra), str(pd.Timestamp(as_of).date()),
           tuple(e["experiment_id"] for e in done), cap, role, str((ctx.state.get("wbk_ml") or {}).get("timing")),
           json.dumps(r, sort_keys=True, default=str), bool((ctx.state.get("wbk_ml") or {}).get("timing_adopted")),
           id(ds.get("products")))
    if key not in _CACHE:
        if len(_CACHE) > 2:
            _CACHE.clear()
        _CACHE[key] = _build(ctx, lines, as_of, r, done, extra, cap, role, ds.get("products"))
    out = {**ds, "wbk_ml": _CACHE[key]}
    sl = mc.slice_for(ctx, role, r["challenger_share"], CAT)
    if sl:
        out["wbk_slice"] = sl
    return out


def _build(ctx, lines, as_of, r, done, extra, cap, role, products=None) -> dict:
    treated = treated_fn(ctx)
    model, val = _propensity(lines, extra, as_of, r, treated, products)
    target = min(mc.target_phase(done), int(cap)) if cap else mc.target_phase(done)
    info = {"rules": r, "target": target, "propensity": val, "phase": 1 if model is not None else 0,
            "propensity_model": model}
    if role == "experiment" or (ctx.state.get("wbk_ml") or {}).get("timing_adopted"):
        info["timing"] = _timing(ctx, lines, extra, as_of, r, treated)
    if info["phase"] and target >= 2:
        df = ppi_service.enrich_dates(uplift_frame(ctx, lines, done, r), "t0", lines, products, r["ppi"])
        fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "wbk|uplift|fold") < 0.5).astype(int)
        cols, v = (ppi_service.uplift_best(df, return_propensity.FEATURES, fold, int(r["uplift_min_per_arm"]),
                                           uplift_model) if len(df)
                   else (return_propensity.FEATURES, {"ok": False, "reason": "belum ada data uji"}))
        info["uplift_validation"] = v
        if v["ok"]:
            info.update(phase=2, uplift=uplift_model.fit(df, cols), n_uplift=int(len(df)))
    if info["phase"] == 2 and target >= 3:
        info.update(phase=3, discount_shares=discount_arms.shares(mc.discount_history(done), r["discounts"],
                                                                  r["bandit_floor"]))
    tm = info.get("timing") or {}
    info["key"] = (f"wbk|{info['phase']}|{info.get('n_uplift', 0)}|{sorted((info.get('discount_shares') or {}).items())}"
                   f"|{bool(tm.get('used'))}|{tm.get('share_members')}")
    return info


def excluded(ctx: EngineContext, ml: dict | None, ex: dict | None = None) -> dict:
    return mc.excluded(ctx, ml, CAT, ex)


def on_launch(ctx: EngineContext, ds: dict, mapping: pd.DataFrame, plan: dict, exp_id: str) -> pd.DataFrame:
    return mc.assign_discounts(ctx, ds.get("wbk_ml"), mapping, plan, exp_id)


def _timing_summary(t: dict | None) -> dict | None:
    if not t:
        return None
    return {k: t[k] for k in ("awake", "low_streak", "share", "n_regular", "used", "share_members", "adopted",
                              "validation", "reason") if k in t}


def summary(ml: dict | None) -> dict | None:
    if not ml:
        return None
    keep = ("phase", "target", "propensity", "uplift_validation", "discount_shares", "n_uplift")
    out = {k: ml[k] for k in keep if k in ml}
    if ml.get("timing"):
        out["timing"] = _timing_summary(ml["timing"])
    return out


def record_launch(ctx: EngineContext, exp_id: str, ml: dict | None) -> None:
    if not ml:
        return
    mc.record(ctx, exp_id, ml, CAT, float(rules(ctx.gov)["challenger_share"]))
    t = ml.get("timing")
    if t and "awake" in t:
        st = ctx.state.setdefault("wbk_ml", {})
        st["timing"] = {k: t[k] for k in ("awake", "low_streak", "share", "n_regular") if k in t}
        st.setdefault("timing_log", []).append({"experiment_id": exp_id, **_timing_summary(t)})
        st["timing_log"] = st["timing_log"][-12:]


def _source_effects(ctx: EngineContext, df: pd.DataFrame) -> dict:
    _, mp = ctx.assignment()
    if "source" not in mp:
        return {}
    d = df.merge(mp[["account_pid", "source"]], on="account_pid", how="left")
    out = {}
    for src, g in d.groupby("source"):
        z = g["z_offer"].to_numpy()
        if (z == 1).sum() < 10 or (z == 0).sum() < 10:
            continue
        r = stratum_effect(g["y"] - g["k"], g["x"], g["z_offer"])
        out[str(src)] = {"est": float(r["est"]), "ci": [float(r["est"] - Z95 * r["se"]), float(r["est"] + Z95 * r["se"])],
                         "n_treated": int((z == 1).sum())}
    return out


def _adopt(ctx: EngineContext, a: dict, eff: dict) -> str | None:
    s, rule = eff.get(SURVIVAL), eff.get(RULE)
    if not s or not rule:
        return None
    win = s["ci"][0] > rule["est"]
    ctx.state.setdefault("wbk_ml", {})["timing_adopted"] = bool(win)
    a.setdefault("ml", {})["timing_adopted"] = bool(win)
    return ("dipakai untuk semua member" if win else "belum mengalahkan aturan 1,5×; tetap sebagai penantang")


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
    df = uplift_frame(ctx, lines, mc.completed(ctx, CAT) + [now], r)
    if df.empty:
        return {"next_phase": 2, "ok": False, "reason": "belum ada data uji"}
    fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "wbk|uplift|fold") < 0.5).astype(int)
    return {"next_phase": 2, **uplift_model.validate(df, fold, int(r["uplift_min_per_arm"]), return_propensity.FEATURES)}


def _timing_lines(t: dict | None, eff: dict, verdict: str | None) -> list[str]:
    if not t:
        return []
    if not t.get("awake"):
        return [f"- Waktu kirim (survival): tidur; member berritme teratur {t.get('share', 0):.1%} dari syarat "
                f"bangun {TIMING['wake_share']:.0%} ({t.get('n_regular', 0):,} member)."]
    v = t.get("validation") or {}
    head = (f"- Waktu kirim (survival): bangun; member teratur {t.get('share', 0):.1%} ({t.get('n_regular', 0):,})"
            + (f", AUC {v['auc']:.3f}" if v.get("auc") is not None else "")
            + ("" if t.get("used") else f", belum dipakai: {v.get('reason', 'validasi gagal')}") + ".")
    out = [head]
    for src, e in sorted(eff.items()):
        out.append(f"  - Jalur {src}: {mc.rp(e['est'])} per member ({mc.rp(e['ci'][0])} s.d. {mc.rp(e['ci'][1])}), "
                   f"{e['n_treated']:,} penerima.")
    if verdict:
        out.append(f"  - Keputusan waktu kirim: {verdict}.")
    return out


def report(ctx: EngineContext, df: pd.DataFrame, a: dict, lines: pd.DataFrame | None = None,
           stage: int = 2) -> list[str]:
    ml = a.get("ml")
    if not ml or not applies(ctx):
        return []
    if stage == 1 and lines is not None:
        ml["early_check"] = early_check(ctx, lines, a)
    out = ["", "## Machine learning WBK", "", f"- Fase berjalan: {NAMES.get(ml['phase'], 'aturan (model belum layak)')}."]
    p = ml.get("propensity") or {}
    if p.get("auc") is not None:
        out.append(f"- Model peluang kembali: AUC {p['auc']:.3f}, Brier {p['brier']:.4f} vs dasar {p['brier_base']:.4f} "
                   f"({p['n_train']:,} baris latih, {p['n_test']:,} uji; {p.get('rows_app', 0):,} baris member App, "
                   f"{p.get('rows_non_app', 0):,} baris member non-App).")
    elif p.get("reason"):
        out.append(f"- Model peluang kembali belum dipakai: {p['reason']}.")
    eff = _source_effects(ctx, df) if (ml.get("timing") or {}).get("used") else {}
    verdict = _adopt(ctx, a, eff) if stage == 2 and eff else None
    return out + _timing_lines(ml.get("timing"), eff, verdict) + mc.outcome_lines(ml, stage) + mc.discount_table(ctx, df, a)
