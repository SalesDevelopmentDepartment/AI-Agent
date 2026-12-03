from __future__ import annotations

from hp.application import complement_planning, planning_service, winback_planning

PLANNERS = {"winback": winback_planning, "complement": complement_planning}


def planner_for(cfg: dict):
    return PLANNERS.get(cfg.get("program"), planning_service)
