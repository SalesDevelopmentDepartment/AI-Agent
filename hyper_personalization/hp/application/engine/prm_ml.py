from __future__ import annotations

import pandas as pd

from hp.application.dataset_service import prm_propensity
from hp.application.engine.context import MAPPING_FILE, OUTCOME_FILE, EngineContext
from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.ml import discount_arms, sku_propensity, uplift_model
from hp.domain.offer import arms
from hp.domain.targeting import sku_personal

DEFAULTS = {"enabled": True, "horizon_days": 14, "train_origins": 3, "origin_step_days": 28, "max_train_rows": 200000,
            "min_auc": 0.6, "p_min": 0.1, "p_max": 0.7, "uplift_min_per_arm": 200, "uplift_explore_share": 0.1,
            "net_clip_quantile": 0.99, "discounts": [5, 10, 15], "bandit_floor": 0.1, "bandit_rounds": 3,
            "challenger_share": 0.2, "train_non_app_permille": 0}
NAMES = {1: "Fase 1 · model peluang beli", 2: "Fase 2 · model uplift", 3: "Fase 3 · bandit diskon"}
HARD_STOPS = ("SUSPEND_GUARDRAIL",)
_CACHE: dict = {}


def rules(gov: dict, cfg: dict | None = None) -> dict:
    r = {**DEFAULTS, **(gov.get("prm_ml") or {})}
    if cfg:
        t, e = cfg["targeting"], cfg["eligibility"]
        r.update({"shrink_k": float(t["interval_shrinkage_k"]), "lookback_days": int(t["affinity_lookback_days"]),
                  "min_sku_days": int(e.get("min_sku_days", sku_personal.MIN_SKU_DAYS))})
    return r


def applies(ctx: EngineContext) -> bool:
    return sku_personal.is_sku(ctx.base_cfg) and bool(rules(ctx.gov)["enabled"])


def completed(ctx: EngineContext) -> list[dict]:
    return [e for e in ctx.state.get("registry", []) if e.get("category") == sku_personal.CATEGORY
            and e.get("result") and (e.get("learning") or {}).get("outcomes_run")]


def target_phase(done: list[dict]) -> int:
    return min(3, max(int(e.get("ml_phase") or 1) for e in done) + 1) if done else 1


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
            parts.append(x.dropna(subset=["z", "net"]))
    if not parts:
        return pd.DataFrame(columns=sku_propensity.FEATURES + ["z", "net"])
    df = pd.concat(parts)
    q = float(r["net_clip_quantile"])
    return df.assign(net=df["net"].clip(df["net"].quantile(1 - q), df["net"].quantile(q)), z=df["z"].astype(int))


def discount_history(done: list[dict]) -> list[dict]:
    out = []
    for e in done:
        lr, res = e.get("learning") or {}, e.get("result") or {}
        if lr.get("discount_arms"):
            out += lr["discount_arms"]
        elif lr.get("discount_pct") is not None and res.get("est") is not None:
            out.append({"discount_pct": lr["discount_pct"], "est": res["est"], "ci": res.get("ci")})
    return out


def champion(ctx: EngineContext) -> dict | None:
    return next((p for p in ctx.state.get("production", []) if p.get("category") == sku_personal.CATEGORY), None)


def _slice(ctx: EngineContext, role: str, r: dict) -> dict | None:
    share = float(r["challenger_share"] or 0)
    if share <= 0 or champion(ctx) is None:
        return None
    if role == "experiment":
        return {"share": share, "keep": "challenger"}
    a = ctx.state.get("active") or {}
    return {"share": share, "keep": "champion"} if a.get("category") == sku_personal.CATEGORY else None


def attach(ctx: EngineContext, ds: dict, lines: pd.DataFrame, as_of, role: str = "experiment",
           cap: int | None = None) -> dict:
    if not applies(ctx):
        return ds
    r = rules(ctx.gov, ctx.base_cfg)
    done = completed(ctx)
    key = (id(lines), len(lines), str(pd.Timestamp(as_of).date()), tuple(e["experiment_id"] for e in done), cap)
    if key not in _CACHE:
        if len(_CACHE) > 2:
            _CACHE.clear()
        _CACHE[key] = _build(ctx, lines, as_of, r, done, ds.get("train_lines"), cap)
    out = {**ds, "prm_ml": _CACHE[key]}
    sl = _slice(ctx, role, r)
    if sl:
        out["prm_slice"] = sl
    return out


def _build(ctx, lines, as_of, r, done, extra=None, cap: int | None = None) -> dict:
    _, val = prm_propensity(lines, as_of, r, extra)
    target = min(target_phase(done), int(cap)) if cap else target_phase(done)
    info = {"rules": r, "target": target, "propensity": val, "phase": 1 if val.get("usable") else 0}
    if info["phase"] and info["target"] >= 2:
        df = uplift_frame(ctx, lines, done, r)
        fold = (hmac_uniform(df.index.astype(str).to_numpy(), ctx.secret, "uplift|fold") < 0.5).astype(int)
        v = uplift_model.validate(df, fold, int(r["uplift_min_per_arm"])) if len(df) else {"ok": False,
                                                                                          "reason": "belum ada data uji"}
        info["uplift_validation"] = v
        if v["ok"]:
            info.update(phase=2, uplift=uplift_model.fit(df), n_uplift=int(len(df)))
    if info["phase"] == 2 and info["target"] >= 3:
        info.update(phase=3, discount_shares=discount_arms.shares(discount_history(done), r["discounts"],
                                                                  r["bandit_floor"]))
    info["key"] = f"{info['phase']}|{info.get('n_uplift', 0)}|{sorted((info.get('discount_shares') or {}).items())}"
    return info


def excluded(ctx: EngineContext, ml: dict | None) -> dict:
    ex = ctx.state["excluded"]
    cat = sku_personal.CATEGORY
    if not ml or cat not in ex:
        return ex
    done = completed(ctx)
    last = max(int(e.get("ml_phase") or 1) for e in done) if done else 0
    hard = any((e.get("result") or {}).get("decision") in HARD_STOPS for e in done)
    rounds = sum(1 for e in done if int(e.get("ml_phase") or 1) == 3)
    again = int(ml["phase"]) == 3 and last == 3 and rounds < int(ml["rules"]["bandit_rounds"])
    if (int(ml["phase"]) > last or again) and not hard:
        return {k: v for k, v in ex.items() if k != cat}
    return ex


def on_launch(ctx: EngineContext, ds: dict, mapping: pd.DataFrame, plan: dict, exp_id: str) -> pd.DataFrame:
    ml = ds.get("prm_ml")
    if not ml:
        return mapping
    sh = ml.get("discount_shares")
    if sh:
        mapping = mapping.assign(discount_pct=discount_arms.assign(mapping["account_id"], sh, ctx.secret, exp_id))
        base = float(plan["cfg"]["offer"]["discount_pct"] or 0)
        if base > 0:
            plan["face_value_max"] = plan["face_value_max"] * float(mapping["discount_pct"].max()) / base
    return mapping


def summary(ml: dict | None) -> dict | None:
    if not ml:
        return None
    keep = ("phase", "target", "propensity", "uplift_validation", "discount_shares", "n_uplift")
    return {k: ml[k] for k in keep if k in ml}


def record_launch(ctx: EngineContext, exp_id: str, ml: dict | None) -> None:
    e = next((x for x in ctx.state.get("registry", []) if x["experiment_id"] == exp_id), None)
    if e is not None and ml:
        e["ml_phase"] = int(ml["phase"]) or 1
    champ, a = champion(ctx), ctx.state.get("active") or {}
    if champ is not None and a.get("ml") is not None:
        a["ml"]["challenger_of"] = champ["experiment_id"]
        a["ml"]["challenger_share"] = float(rules(ctx.gov)["challenger_share"])


def _rp(v: float) -> str:
    return ("-" if v < 0 else "") + f"Rp{abs(v):,.0f}"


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
    if not ml:
        return []
    if stage == 1 and lines is not None:
        ml["early_check"] = early_check(ctx, lines, a)
    out = ["", "## Machine learning PRM", "", f"- Fase berjalan: {NAMES.get(ml['phase'], 'aturan (model belum layak)')}."]
    if ml.get("challenger_of"):
        out.append(f"- Penantang bagi juara {ml['challenger_of']} pada {ml['challenger_share']:.0%} member; "
                   "menggantikan juara hanya bila batas bawah efeknya melebihi estimasi juara.")
    p = ml.get("propensity") or {}
    if p.get("auc") is not None:
        out.append(f"- Model peluang beli: AUC {p['auc']:.3f}, Brier {p['brier']:.4f} vs dasar {p['brier_base']:.4f} "
                   f"({p['n_train']:,} baris latih, {p['n_test']:,} uji; {p.get('rows_app', 0):,} baris member App, "
                   f"{p.get('rows_non_app', 0):,} baris member non-App).")
    elif p.get("reason"):
        out.append(f"- Model peluang beli belum dipakai: {p['reason']}.")
    ec = ml.get("early_check") if stage == 1 else None
    if ec:
        verdict = "kemungkinan lolos" if ec.get("ok") else "belum lolos"
        detail = (f"; separuh atas {_rp(ec['top_half_effect'])}, separuh bawah {_rp(ec['bottom_half_effect'])} per member"
                  if ec.get("top_half_effect") is not None else "")
        out.append(f"- Pengecekan awal Fase {ec['next_phase']} dari data gelombang 1: {verdict}"
                   f"{' (' + ec['reason'] + ')' if ec.get('reason') else ''}{detail}. Keputusan resmi tetap setelah "
                   "fase ini selesai.")
    u = ml.get("uplift_validation")
    if u:
        out.append(f"- Model uplift: {'dipakai' if u.get('ok') else 'belum dipakai, ' + u.get('reason', '')}"
                   + (f"; separuh atas {_rp(u['top_half_effect'])}, separuh bawah {_rp(u['bottom_half_effect'])} "
                      f"per member" if u.get("top_half_effect") is not None else "") + ".")
    if ml.get("discount_shares"):
        out.append("- Porsi diskon (Thompson sampling): " + ", ".join(
            f"{k.replace('diskon_', '')}% {v:.0%}" for k, v in sorted(ml["discount_shares"].items())) + ".")
    _, mp = ctx.assignment()
    if "discount_pct" in mp:
        arm_of = mp.set_index("account_pid")["discount_pct"].map(discount_arms.arm)
        res = arms.compare(df, arm_of)
        if res.get("available"):
            a["discount_results"] = [{"discount_pct": int(k.split("_")[1]), "est": v["est"], "ci": v["ci"], "n": v["n"]}
                                     for k, v in res["arms"].items()]
            e = next((x for x in ctx.state.get("registry", []) if x["experiment_id"] == a["experiment_id"]), None)
            if e is not None:
                e.setdefault("learning", {})["discount_arms"] = a["discount_results"]
            out += ["", "| Diskon | Penerima | Margin bersih vs kontrol / member | CI 95% |", "|---|---|---|---|"]
            out += [f"| {r['discount_pct']}% | {r['n']:,} | {_rp(r['est'])} | {_rp(r['ci'][0])} s.d. {_rp(r['ci'][1])} |"
                    for r in sorted(a["discount_results"], key=lambda r: r["discount_pct"])]
    return out

