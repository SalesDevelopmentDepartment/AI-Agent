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


def test_till_vouchers_use_their_own_view_rate_without_timing_boost():
    v = _v().assign(channel=["in_app_offer", "pos_voucher", "push", "pos_voucher", "pos_voucher"])
    t = programs.terms(v, {**SCEN, "pos_view_rate": 0.2})
    assert t.loc[0, "view_rate"] == 0.5 and t.loc[1, "view_rate"] == 0.2 and t.loc[4, "view_rate"] == 0.2
    assert programs.terms(v, SCEN).loc[1, "view_rate"] == 0.5


def test_lifts_by_program():
    l = lifts(_v(), CAL, SCEN)
    assert l[0] > l[1] > 1.0
    assert abs(l[2] - np.exp(0.15)) < 1e-9
    assert lifts(_v(), CAL, {**SCEN, "slope_multiplier": 0.0})[2] == 1.0
    assert (lifts(_v(), CAL, {**SCEN, "max_conversion": True}) > 1e6).all()


def test_promo_awareness_strengthens_calibrated_slope_and_discovery_gets_trial():
    v = _v().assign(program=["promotion", "promotion", "promotion", "promotion", "discovery"])
    full = lifts(v, CAL, SCEN)
    corrected = lifts(v, CAL, {**SCEN, "promo_awareness": 0.5})
    assert corrected[0] > full[0] and np.isclose(np.log(corrected[0]), 2 * np.log(full[0]))
    assert corrected[2] == full[2]
    t = programs.terms(v, {**SCEN, "discovery_trial": 0.04})
    assert t.loc[4, "trial"] == 0.04 and (t.loc[:3, "trial"] == 0).all()
    assert programs.terms(v.assign(discount_pct=5.0), {**SCEN, "discovery_trial": 0.04}).loc[4, "trial"] == 0.02
    assert programs.awareness({"promo_awareness": 0.0}) == 0.05 and programs.awareness({}) == 1.0
