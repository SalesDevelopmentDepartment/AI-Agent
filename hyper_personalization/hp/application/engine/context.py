from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from hp.application.ports import (DeliverySource, EngineStorage, ExposureEventSource, FeedbackSource,
                                  InventorySource, RedemptionSource)
from hp.domain.engine.state import new_state

ASSIGNMENT_FILE = "experiment_assignment.csv"
MAPPING_FILE = "id_mapping_RESTRICTED.csv"
OUTCOME_FILE = "data_science__experiment_outcomes.csv"
OUTCOME_COLUMNS = ["account_pid", "cohort", "z_offer", "s_flag", "y", "x", "k"]


@dataclass
class EngineContext:
    storage: EngineStorage
    base_cfg: dict
    gov: dict
    secret: bytes
    inventory: InventorySource | None = None
    feedback: FeedbackSource | None = None
    code_version: str = "tidak diketahui"
    state: dict = field(default_factory=new_state)
    redemption: RedemptionSource | None = None
    delivery: DeliverySource | None = None
    exposure_events: ExposureEventSource | None = None
    peers: tuple = ()
    programs: tuple = ()

    @property
    def program(self) -> str:
        return self.base_cfg.get("program") or "promotion"

    def log(self, as_of, event: str, **kw) -> None:
        self.state["history"].append({"date": str(pd.Timestamp(as_of).date()), "event": event, **kw})

    @property
    def active(self) -> dict | None:
        return self.state["active"]

    def assignment(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        run = self.active["plan_dir"]
        asg = self.storage.read_frame(run, ASSIGNMENT_FILE)
        mp = self.storage.read_frame(run, MAPPING_FILE, dtype={"account_id": "string", "sku": "string",
                                                               "sku_category": "string"})
        return asg, mp
