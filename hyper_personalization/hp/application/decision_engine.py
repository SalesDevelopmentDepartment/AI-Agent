from __future__ import annotations

import pandas as pd

from hp.application.engine import contact_policy, data_check, evaluation, ladder, launch, production
from hp.application.engine.context import ASSIGNMENT_FILE, MAPPING_FILE, EngineContext
from hp.application.engine.exposure_check import monitor_exposure
from hp.application.engine.guardrail_check import monitor_active
from hp.application.engine.production_guardrail import monitor_production
from hp.application.ports import (DeliverySource, EngineStorage, ExposureEventSource, FeedbackSource,
                                  InventorySource, RedemptionSource)
from hp.domain.engine.state import new_state

__all__ = ["ASSIGNMENT_FILE", "MAPPING_FILE", "DecisionEngine"]

RUNNING = ("RUNNING_STAGE1", "RUNNING_STAGE2", "WAIT_COHORT2")


class DecisionEngine:
    def __init__(self, storage: EngineStorage, base_cfg: dict, gov: dict, secret: bytes,
                 inventory: InventorySource | None = None, feedback: FeedbackSource | None = None,
                 redemption: RedemptionSource | None = None, delivery: DeliverySource | None = None,
                 exposure_events: ExposureEventSource | None = None, code_version: str = "tidak diketahui",
                 peers: tuple = (), programs: tuple = ()):
        self.ctx = EngineContext(storage, base_cfg, gov, secret, inventory=inventory, feedback=feedback,
                                 code_version=code_version, state=storage.load_state() or new_state(),
                                 redemption=redemption, delivery=delivery, exposure_events=exposure_events,
                                 peers=tuple(peers), programs=tuple(programs))

    @property
    def state(self) -> dict:
        return self.ctx.state

    @property
    def storage(self) -> EngineStorage:
        return self.ctx.storage

    def save(self) -> None:
        self.ctx.storage.save_state(self.ctx.state)

    def step(self, ds: dict, lines: pd.DataFrame, prep_info: dict, as_of, outcome_transform=None) -> dict:
        as_of = pd.Timestamp(as_of)
        s = self.state["status"]
        fresh = data_check.check(self.ctx, lines, as_of)
        if s == "IDLE":
            if self.state.get("next_check") and as_of < pd.Timestamp(self.state["next_check"]):
                out = {"action": "WAIT", "until": self.state["next_check"]}
            elif fresh["stale"]:
                out = data_check.hold(fresh)
            else:
                out = launch.plan_and_launch(self.ctx, ds, lines, prep_info, as_of)
        elif s in RUNNING:
            guard = monitor_active(self.ctx, ds, as_of)
            monitor_exposure(self.ctx, as_of)
            if guard["suspend"]:
                out = evaluation.suspend(self.ctx, as_of, guard)
            elif s == "WAIT_COHORT2":
                out = data_check.hold(fresh) if fresh["stale"] else launch.maybe_launch_cohort2(self.ctx, ds, lines, as_of)
            else:
                if not fresh["stale"]:
                    ladder.maybe_send(self.ctx, ds, lines, as_of)
                out = evaluation.maybe_evaluate(self.ctx, ds, lines, as_of, outcome_transform, fresh)
        else:
            raise RuntimeError(f"State tidak dikenal: {s}")
        monitor_production(self.ctx, ds, as_of)
        if not fresh["stale"]:
            production.ladder_vouchers(self.ctx, lines, as_of)
            production.rollouts(self.ctx, ds, lines, as_of)
        production.holdout_evaluations(self.ctx, lines, as_of, fresh)
        contact_policy.monitor(self.ctx, as_of)
        self.state["last_step"] = str(as_of.date())
        self.state["program"] = self.ctx.program
        self.save()
        return out
