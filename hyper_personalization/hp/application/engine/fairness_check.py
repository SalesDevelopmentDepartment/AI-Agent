from __future__ import annotations

import pandas as pd

from hp.application import fairness_service
from hp.application.dataset_service import account_profile
from hp.application.engine.context import EngineContext


def check(ctx: EngineContext, ds, lines, as_of, run, eligible_ids, recipient_ids, discount_pct, face_value,
          ref: str) -> dict:
    attrs = fairness_service.attributes(ds["accounts"], ds.get("stores"), account_profile(lines, as_of), as_of)
    r = fairness_service.report(attrs, eligible_ids, recipient_ids, discount_pct, face_value,
                                ctx.gov.get("fairness", {}))
    md = "\n".join([f"# Fairness: {ref}", ""] + fairness_service.summary_lines(r)) + "\n"
    ctx.storage.write(run, {"data_science__fairness.csv": r["table"], "management__fairness.md": md})
    ctx.log(as_of, "FAIRNESS_CHECK", ref=ref, overall_access_rate=r["overall_access_rate"], flags=r["flags"])
    return {"as_of": str(pd.Timestamp(as_of).date()), "overall_access_rate": r["overall_access_rate"],
            "flags": r["flags"], "uniform_discount_depth": r["uniform_discount_depth"]}


def benefit(ctx: EngineContext, ds, lines, as_of, run, outcomes: pd.DataFrame, stage: int) -> list[str]:
    a = ctx.active
    _, mapping = ctx.assignment()
    df = outcomes.merge(mapping, on="account_pid", how="inner")
    df["account_id"] = df["account_id"].astype(str)
    t0 = pd.Timestamp(a["t0_c1"])
    attrs = fairness_service.attributes(ds["accounts"], ds.get("stores"), account_profile(lines, t0), t0)
    r = fairness_service.benefit_report(attrs, df, ctx.gov.get("fairness", {}))
    lines_md = fairness_service.benefit_lines(r)
    ctx.storage.write(run, {"data_science__fairness_benefit.csv": r["table"]})
    rows = r["table"].to_dict("records") if len(r["table"]) else []
    ctx.state["fairness_benefit"] = {"experiment_id": a["experiment_id"], "stage": stage,
                                     "as_of": str(pd.Timestamp(as_of).date()), "flags": r["flags"],
                                     "heterogeneity": r["heterogeneity"], "n_targeted": r["n_targeted"],
                                     "table": rows}
    ctx.log(as_of, "FAIRNESS_BENEFIT", experiment_id=a["experiment_id"], stage=stage, flags=r["flags"])
    return lines_md
