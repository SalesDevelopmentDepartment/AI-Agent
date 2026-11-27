from __future__ import annotations

import copy

INITIAL_STATE = {"status": "IDLE", "cycle": 0, "excluded": {}, "underpowered_retries": {},
                 "production": [], "active": None, "history": [], "next_check": None}


def new_state() -> dict:
    return copy.deepcopy(INITIAL_STATE)
