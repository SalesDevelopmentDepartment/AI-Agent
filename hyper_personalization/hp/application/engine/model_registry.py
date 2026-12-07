from __future__ import annotations

import pandas as pd

from hp.application import mlops_service
from hp.application.dataset_service import account_profile
from hp.application.engine.context import EngineContext

CARD_FILE = "data_science__model_card.md"
APPROVAL = "Otomatis oleh mesin di dalam batas governance yang ditetapkan manajemen (hash governance tercatat)."
ROLLBACK = ("Hentikan offer kebijakan ini dan kembali ke kondisi tanpa offer personal untuk kategori ini. "
            "Assignment dan log tetap disimpan untuk audit.")
EVAL_KEYS = ("projection", "segment_results", "source_results", "habit", "reactivation", "discount_results", "ml",
             "exposure", "supplier_sales")
STATUS = {"SCALE_UP_CONTROLLED": "produksi", "SUSPEND_GUARDRAIL": "dihentikan (guardrail)"}


def _entry(ctx: EngineContext, experiment_id: str) -> dict | None:
    return next((e for e in ctx.state.get("registry", []) if e["experiment_id"] == experiment_id), None)


def register_launch(ctx: EngineContext, ds, lines, prep_info: dict, as_of, run: str, scored: pd.DataFrame,
                    plan: dict, cfg: dict, policy_version: str) -> dict:
    frame = mlops_service.feature_frame(scored, account_profile(lines, as_of))
    an = cfg["analysis"]
    design = {k: v for k, v in plan["design_row"].items() if isinstance(v, (int, float, str))}
    design.update({"alpha": an["alpha"], "power": an.get("power"), "n_stages": an["n_stages"],
                   "hurdle_per_account": an.get("hurdle_per_account"),
                   "discount_pct": cfg["offer"]["discount_pct"]})
    extra = (["Consent penawaran diasumsikan dari aktivasi app, menunggu konfirmasi legal."]
             if prep_info.get("assume_app_consent") else [])
    entry = {"experiment_id": cfg["experiment_id"], "category": plan["category"], "policy_version": policy_version,
             "registered_at": str(pd.Timestamp(as_of).date()), "status": "eksperimen",
             "code_version": ctx.code_version, "config_hash": mlops_service.digest(cfg),
             "governance_hash": mlops_service.digest(ctx.gov), "approval": APPROVAL, "rollback": ROLLBACK,
             "data": {"as_of": str(pd.Timestamp(as_of).date()), "n_accounts": int(len(ds["accounts"])),
                      "n_eligible": int(scored["eligible"].sum()), "n_lines": int(len(lines)),
                      "lines_from": str(pd.Timestamp(lines["ts"].min()).date()),
                      "lines_to": str(pd.Timestamp(lines["ts"].max()).date()),
                      "identity_share_sales": prep_info.get("identity_share_sales"),
                      "share_sales_cogs_imputed": prep_info.get("share_sales_cogs_imputed")},
             "targeting": cfg["targeting"], "design": design,
             "feature_profile": mlops_service.feature_profiles(frame), "extra_limitations": extra}
    ctx.state.setdefault("registry", []).append(entry)
    ctx.storage.write(run, {CARD_FILE: mlops_service.model_card(entry)})
    ctx.log(as_of, "POLICY_REGISTERED", experiment_id=entry["experiment_id"], policy_version=policy_version,
            code_version=ctx.code_version, config_hash=entry["config_hash"])
    return entry


def record_decision(ctx: EngineContext, as_of, run: str, active: dict, code: str) -> None:
    entry = _entry(ctx, active["experiment_id"])
    if entry is None:
        return
    est = active.get("last_estimate") or {}
    entry["status"] = "tidak menggantikan juara" if active.get("champion_kept") else STATUS.get(code, "tidak dilanjutkan")
    entry["result"] = {"decision": code, "date": str(pd.Timestamp(as_of).date()), "est": est.get("est"),
                       "ci": est.get("ci")}
    entry["learning"] = {**(entry.get("learning") or {}), "program": ctx.program, "plan_dir": active.get("plan_dir"),
                         "t0": {"1": active.get("t0_c1"), "2": active.get("t0_c2")},
                         "outcomes_run": active.get("outcomes_run"),
                         "discount_pct": (active.get("cfg") or {}).get("offer", {}).get("discount_pct"),
                         "face_value_max": active.get("face_value_max"),
                         "supplier": (active.get("cfg") or {}).get("offer", {}).get("supplier"),
                         "promo_id": (active.get("cfg") or {}).get("offer", {}).get("supplier_promo_id"),
                         "funded_share": (active.get("cfg") or {}).get("offer", {}).get("funded_share")}
    entry["evaluation"] = {k: active[k] for k in EVAL_KEYS if active.get(k) is not None}
    ctx.storage.write(run, {CARD_FILE: mlops_service.model_card(entry)})


def check_drift(ctx: EngineContext, lines, as_of, run: str, p: dict, scored: pd.DataFrame) -> dict | None:
    entry = _entry(ctx, p["experiment_id"])
    if entry is None:
        return None
    frame = mlops_service.feature_frame(scored, account_profile(lines, as_of))
    r = mlops_service.drift_report(entry["feature_profile"], frame, ctx.gov.get("drift", {}))
    files = {"data_science__drift.json": r}
    if r["level"] in ("waspada", "alert"):
        files.update({"management__drift.md": "\n".join(
            [f"# Drift fitur: {entry['policy_version']}", ""] + mlops_service.drift_lines(r)) + "\n"})
    ctx.storage.write(run, files)
    ctx.log(as_of, "DRIFT_CHECK", experiment_id=p["experiment_id"], level=r["level"],
            psi={f: x["psi"] for f, x in r["features"].items()})
    if r["level"] == "alert":
        ctx.log(as_of, "DRIFT_ALERT", experiment_id=p["experiment_id"], alerts=r["alerts"])
    return {"as_of": str(pd.Timestamp(as_of).date()), "level": r["level"], "alerts": r["alerts"]}



def record_stop(ctx: EngineContext, as_of, run: str, experiment_id: str, status: str, reason: str) -> None:
    entry = _entry(ctx, experiment_id)
    if entry is None:
        return
    entry["status"] = status
    entry["stopped"] = {"date": str(pd.Timestamp(as_of).date()), "reason": reason}
    ctx.storage.write(run, {CARD_FILE: mlops_service.model_card(entry)})
