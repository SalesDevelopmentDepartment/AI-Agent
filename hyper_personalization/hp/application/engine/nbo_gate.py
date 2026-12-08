from __future__ import annotations

import pandas as pd

from hp.application import nbo_service
from hp.application.engine.context import EngineContext

KEEP = ("active", "segmentation", "weights", "programs", "value", "experiments", "explore_share", "reason")


def state(ctx: EngineContext) -> dict:
    return ctx.state.setdefault("nbo", {"active": False})


def check(ctx: EngineContext, lines: pd.DataFrame, as_of) -> dict:
    st = state(ctx)
    r = nbo_service.rules(ctx.gov)
    day = str(pd.Timestamp(as_of).date())
    if not r["enabled"]:
        st.update(active=False, reason="dimatikan di governance", checked=day)
        return st
    if st.get("checked") == day:
        return st
    was = bool(st.get("active"))
    res = nbo_service.decide([ctx.storage] + list(ctx.peers), lines, as_of, ctx.gov)
    st.clear()
    st.update({k: res[k] for k in KEEP if k in res}, checked=day)
    if bool(st.get("active")) != was:
        ctx.log(as_of, "NBO_ACTIVE" if st.get("active") else "NBO_SLEEP", reason=st.get("reason"),
                segmentation=st.get("segmentation"))
    return st


def plan(ctx: EngineContext, base: dict) -> dict | None:
    st = ctx.state.get("nbo") or {}
    if not st.get("active") or not nbo_service.rules(ctx.gov)["enabled"]:
        return None
    progs = sorted(set(base["programs"]) | set(st.get("programs") or []))
    return {**base, "mode": "nbo", "programs": progs, "segment_weights": st["weights"],
            "segmentation": st.get("segmentation") or "rfm"}
