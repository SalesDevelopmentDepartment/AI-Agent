from __future__ import annotations

from hp.interfaces.web.engines.catalog import actions, assurance, experience, insight, intelligence, orchestration
from hp.interfaces.web.engines.catalog.layers import LAYERS, PHASES, STATUSES

ENGINE_CATALOG = [*intelligence.MODULES, *actions.MODULES, *orchestration.MODULES,
                  *experience.MODULES, *insight.MODULES, *assurance.MODULES]

__all__ = ["ENGINE_CATALOG", "LAYERS", "PHASES", "STATUSES"]
