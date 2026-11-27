import math

import numpy as np
import pandas as pd
import pytest

from hp.domain.experiment import decision, estimation, power, sequential
from hp.domain.experiment.randomization import offer_probabilities


def test_obf_boundaries_match_published_values():
    assert sequential.obf_boundaries(0.05, 1)[0] == pytest.approx(1.95996, abs=1e-4)
    interim, final = sequential.obf_boundaries(0.05, 2)
    assert interim == pytest.approx(2.797, abs=2e-3)
    assert final == pytest.approx(1.977, abs=2e-3)


@pytest.mark.parametrize("design,var_h,var_l", [
    ({"type": "three_arm", "shares": {"A": 1 / 3, "B": 1 / 3, "C": 1 / 3}, "q": 0.2}, 0.001389, 0.001339),
    ({"type": "stratified", "p_treat_s1": 0.5, "p_treat_s0": 0.2}, 0.001333, 0.000521),
])
def test_analytic_variance_matches_design_discussion(design, var_h, var_l):
    P1, P0 = offer_probabilities(design)
    row = power.analytic_row("x", 3000, 12000, 1.0, 1.0, P1, P0, 0.05, 0.8, 1, 0.0)
    assert row["SE_theta_H"] ** 2 == pytest.approx(var_h, abs=2e-6)
    assert row["SE_delta_HL"] ** 2 == pytest.approx(var_h + var_l, abs=4e-6)


def test_targeting_identity():
    p, tH, tL = 0.2, 10.0, 2.0
    tau_R = p * tH + (1 - p) * tL
    assert tH - tau_R == pytest.approx((1 - p) * (tH - tL))


def _sim(n=40000, tau_h=50.0, tau_l=10.0, seed=0, p_s1=0.5, p_s0=0.2):
    rng = np.random.default_rng(seed)
    s = (rng.random(n) < 0.2).astype(int)
    x = rng.gamma(2.0, 500.0, n)
    y = 0.8 * x + rng.normal(0, 300, n)
    z = (rng.random(n) < np.where(s == 1, p_s1, p_s0)).astype(int)
    y = y + z * np.where(s == 1, tau_h, tau_l)
    return pd.DataFrame({"s_flag": s, "z_offer": z, "x": x, "y": y, "k": z * 5.0})


def test_estimator_recovers_known_effects_and_cuped_reduces_se():
    df = _sim()
    res = estimation.estimate(df)
    assert abs(res["tau_H"]["est"] - 50) < 4 * res["tau_H"]["se"]
    assert abs(res["tau_L"]["est"] - 10) < 4 * res["tau_L"]["se"]
    assert res["primary"]["est"] == pytest.approx(res["tau_H"]["est"] - 5.0)
    assert res["tau_H"]["se"] < res["tau_H_no_cuped"]["se"]


def test_estimator_unbiased_under_null():
    ests = [estimation.estimate(_sim(n=8000, tau_h=0, tau_l=0, seed=i))["tau_H"]["est"] for i in range(40)]
    se = estimation.estimate(_sim(n=8000, tau_h=0, tau_l=0, seed=999))["tau_H"]["se"]
    assert abs(np.mean(ests)) < 3 * se / math.sqrt(40)


def test_gatekeeping_blocks_secondary_when_primary_fails():
    res = estimation.estimate(_sim(n=4000, tau_h=0.0, tau_l=-200.0, seed=3))
    assert not res["gatekeeping"]["primary_significant_positive"]
    assert not res["gatekeeping"]["targeting_advantage_confirmed"]


@pytest.mark.parametrize("ci,hurdle,target,stage,n_stages,breach,expected", [
    ((10, 30), 5, 20, 1, 1, None, "SCALE_UP_CONTROLLED"),
    ((1, 9), 8, 20, 1, 1, None, "REDESIGN_BELOW_HURDLE"),
    ((-30, -1), 5, 20, 1, 1, None, "STOP_NEGATIVE"),
    ((-5, 5), 5, 10, 1, 1, None, "STOP_NEGLIGIBLE"),
    ((-50, 50), 5, 10, 1, 1, None, "UNDERPOWERED"),
    ((-50, 50), 5, 10, 1, 2, None, "CONTINUE_TO_NEXT_STAGE"),
    ((10, 30), 5, 20, 1, 2, None, "STOP_EARLY_EFFICACY"),
    ((10, 30), None, None, 1, 1, None, "PARAMETERS_NOT_SET"),
    ((10, 30), 5, 20, 1, 1, ["stockout"], "SUSPEND_GUARDRAIL"),
])
def test_decision_rules(ci, hurdle, target, stage, n_stages, breach, expected):
    primary = {"est": (ci[0] + ci[1]) / 2, "ci": ci}
    assert decision.decide(primary, hurdle, target, breach, stage, n_stages)["code"] == expected


@pytest.mark.parametrize("ci,expected", [
    ((-4612, 23482), "UNDERPOWERED"),
    ((-8000, 12000), "STOP_NEGLIGIBLE"),
])
def test_negligible_requires_ruling_out_meaningful_effect(ci, expected):
    primary = {"est": (ci[0] + ci[1]) / 2, "ci": ci}
    assert decision.decide(primary, 0, 15400, None, 1, 1, min_effect_of_interest=17580)["code"] == expected


def test_precision_warning_on_wide_significant_ci():
    d = decision.decide({"est": 40, "ci": (5, 75)}, 2, 10)
    assert d["code"] == "SCALE_UP_CONTROLLED" and d["peringatan_presisi"]


def test_optimal_allocation_respects_budget_and_prefers_balance():
    P1, P0 = power.optimal_allocation(3000, 12000, 1.0, 1.0, 2000)
    assert P1 * 3000 + P0 * 12000 == pytest.approx(2000, abs=1)
    P1h, _ = power.optimal_allocation(3000, 12000, 1.0, 1.0, 2000, objective="theta_H")
    assert P1h == pytest.approx(0.5, abs=0.01)
