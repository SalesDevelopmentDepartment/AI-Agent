from __future__ import annotations

from hp.application import (availability_planning, bundle_planning, complement_planning, discovery_planning, planning_service,
                            loyalty_planning, replenishment_planning, sku_promotion_planning, supplier_planning,
                            winback_planning)
from hp.domain.targeting import sku_personal

PLANNERS = {"winback": winback_planning, "complement": complement_planning, "discovery": discovery_planning,
            "bundle": bundle_planning, "replenishment": replenishment_planning, "loyalty": loyalty_planning,
            "supplier": supplier_planning, "availability": availability_planning}


def planner_for(cfg: dict):
    if sku_personal.is_sku(cfg):
        return sku_promotion_planning
    return PLANNERS.get(cfg.get("program"), planning_service)
