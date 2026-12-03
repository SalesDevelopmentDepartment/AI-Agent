from __future__ import annotations

from hp.application import (bundle_planning, complement_planning, discovery_planning, planning_service,
                            loyalty_planning, replenishment_planning, supplier_planning, winback_planning)

PLANNERS = {"winback": winback_planning, "complement": complement_planning, "discovery": discovery_planning,
            "bundle": bundle_planning, "replenishment": replenishment_planning, "loyalty": loyalty_planning,
            "supplier": supplier_planning}


def planner_for(cfg: dict):
    return PLANNERS.get(cfg.get("program"), planning_service)
