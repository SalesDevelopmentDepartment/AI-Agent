import numpy as np
import pandas as pd

from hp.application.simulation_service import lifts
from hp.domain.simulation import programs, response

SCEN = {"slope_multiplier": 1.0, "view_rate": 0.5, "reminder_log_odds": 0.15, "points_perceived_value": 0.6,
        "points_cost_ratio": 0.7, "bundle_attach": 0.5, "personal_timing_view_boost": 0.1}
CAL = {"pooled_slope": 2.0, "categories": {}}


def _v():
    return pd.DataFrame({"category": "kopi", "discount_pct": [10.0, 10.0, 0.0, 10.0, 10.0],
                         "benefit": [None, "points", None, None, None],
                         "bundle_with": [None, None, None, "roti", None],
                         "timing_arm": ["fixed", "fixed", "fixed", "fixed", "personal"]})


def test_program_terms():
    t = programs.terms(_v(), SCEN)
    assert t.loc[1, "lift_pct"] == 6.0 and t.loc[1, "cost_pct"] == 7.0
    assert bool(t.loc[2, "reminder"]) and t.loc[3, "attach"] == 0.5 and t.loc[0, "attach"] == 1.0
    assert abs(t.loc[4, "view_rate"] - 0.55) < 1e-9 and t.loc[0, "view_rate"] == 0.5


def test_lifts_by_program():
    l = lifts(_v(), CAL, SCEN)
    assert l[0] > l[1] > 1.0
    assert abs(l[2] - np.exp(0.15)) < 1e-9
    assert lifts(_v(), CAL, {**SCEN, "slope_multiplier": 0.0})[2] == 1.0
    assert (lifts(_v(), CAL, {**SCEN, "max_conversion": True}) > 1e6).all()
