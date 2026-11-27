import numpy as np
import pandas as pd
import pytest

from hp.domain.customer import features
from hp.domain.experiment import randomization as assignment
from hp.domain.recommendation import buy_it_again
from hp.domain.sales.transactions import account_window_sum, prepare_lines
from hp.domain.targeting import policy as targeting
from hp.infrastructure.synthetic import generator as synthetic

SECRET = b"test-secret"


def test_hmac_assignment_deterministic_and_proportional():
    ids = [f"A{i}" for i in range(20000)]
    u1 = assignment.hmac_uniform(ids, SECRET, "E1|offer")
    assert np.array_equal(u1, assignment.hmac_uniform(ids, SECRET, "E1|offer"))
    assert abs((u1 < 0.2).mean() - 0.2) < 0.01
    u2 = assignment.hmac_uniform(ids, SECRET, "E1|arm")
    assert abs(np.corrcoef(u1, u2)[0, 1]) < 0.03
    assert not np.array_equal(u1, assignment.hmac_uniform(ids, b"other", "E1|offer"))


@pytest.mark.parametrize("design", [
    {"type": "three_arm", "shares": {"A": 1 / 3, "B": 1 / 3, "C": 1 / 3}, "q": 0.2},
    {"type": "stratified", "p_treat_s1": 0.5, "p_treat_s0": 0.2},
    {"type": "hybrid", "share_c": 0.15, "p_treat_s1": 0.5, "p_treat_s0": 0.2},
])
def test_assign_realised_offer_rates_match_design(design):
    n = 30000
    df = pd.DataFrame({"account_id": [f"A{i}" for i in range(n)], "s_flag": (np.arange(n) % 5 == 0).astype(int),
                       "score": 0.0})
    a = assignment.assign(df, design, "E1", SECRET, "TP-v1", "2026-01-01")
    P1, P0 = assignment.offer_probabilities(design)
    assert abs(a.loc[a.s_flag == 1, "z_offer"].mean() - P1) < 0.02
    assert abs(a.loc[a.s_flag == 0, "z_offer"].mean() - P0) < 0.01
    assert "account_id" not in a.columns
    if design["type"] == "three_arm":
        assert a.loc[a.arm == "A", "z_offer"].sum() == 0
        c = a[a.arm == "C"]
        assert (c["z_offer"] == c["s_flag"]).all()


def test_assign_requires_selected_design():
    with pytest.raises(ValueError):
        assignment.assign(pd.DataFrame({"account_id": ["A"], "s_flag": [0], "score": [0.0]}), None, "E", SECRET, "v", "d")


def test_overdue_gain_shape():
    g = targeting.overdue_gain([0.5, 1.4, 2.0, 3.0, 4.0, 8.0, np.nan], 0.8, 2.0, 4.0, 4.0)
    assert g[0] == 0 and 0 < g[1] < 1 and g[2] == g[3] == g[4] == 1
    assert 0 < g[5] < 1 and g[6] == 0


@pytest.fixture(scope="module")
def small():
    ds = synthetic.generate(n_accounts=300, seed=3)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_prepare_lines_dedupes_and_imputes(small):
    ds, lines, info = small
    assert info["n_duplicate_lines_removed"] > 0
    assert lines["cogs"].notna().all()
    assert np.allclose(lines["contribution"], lines["net_sales"] - lines["cogs"] + lines["supplier_funding"])


def test_features_are_point_in_time(small):
    _, lines, _ = small
    as_of = pd.Timestamp("2026-03-01")
    f1 = features.account_features(lines, as_of)
    future = lines[lines["ts"] >= as_of].copy()
    future["net_sales"] *= 100
    f2 = features.account_features(pd.concat([lines[lines["ts"] < as_of], future]), as_of)
    pd.testing.assert_frame_equal(f1.sort_values("account_id").reset_index(drop=True),
                                  f2.sort_values("account_id").reset_index(drop=True))


def test_category_interval_shrinkage_bounded(small):
    _, lines, _ = small
    cf, prior = features.category_features(lines, "2026-03-01", "coffee")
    assert cf["interval_shrunk"].notna().all() and (cf["interval_shrunk"] > 0).all()
    few = cf[cf["n_cat_purchase_days"] <= 1]
    assert np.allclose(few["interval_shrunk"], prior)


def test_window_sum_includes_zero_purchase_accounts(small):
    _, lines, _ = small
    s = account_window_sum(lines, ["NOT-A-CUSTOMER"], "2026-01-01", "2026-02-01")
    assert s.loc["NOT-A-CUSTOMER"] == 0.0


def test_buy_it_again_beats_popularity_on_repeat_data(small):
    _, lines, _ = small
    r = buy_it_again.evaluate(lines, "2026-06-01")
    assert r["personal_frequency_recency"]["recall@10"] > r["popularity_baseline"]["recall@10"]
