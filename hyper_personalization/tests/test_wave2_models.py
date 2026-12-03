import numpy as np
import pandas as pd
import pytest

from hp.application import demand_service
from hp.application.engine import payload_hints
from hp.domain.customer import btyd, propensity, timing_backtest
from hp.domain.demand.holidays import week_flags
from hp.domain.offer import hints
from hp.domain.sales.transactions import prepare_lines
from hp.domain.substitute import pairs as sbs
from hp.infrastructure.synthetic import generator as synthetic


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=1200, seed=11)
    lines, _ = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, lines["ts"].max().normalize()


def test_bgnbd_recovers_sensible_behaviour(data):
    _, lines, as_of = data
    s = btyd.summary(lines, as_of)
    p = btyd.fit_bgnbd(s)
    e = btyd.expected_trips(p, s, 90)
    assert np.isfinite(e).all() and (e >= 0).all()
    alive = btyd.p_alive(p, s)
    assert ((alive > 0) & (alive <= 1)).all()
    hi, lo = s["x"] >= s["x"].quantile(0.9), s["x"] <= s["x"].quantile(0.1)
    assert e[hi.to_numpy()].mean() > e[lo.to_numpy()].mean()
    g = btyd.fit_gamma_gamma(s)
    assert (btyd.expected_value_per_trip(g, s) > 0).all()


def test_kaplan_meier_is_monotone():
    t = np.array([5, 7, 7, 10, 14, 14, 21, 30], dtype=float)
    e = np.array([1, 1, 0, 1, 1, 1, 0, 1])
    times, surv = timing_backtest.kaplan_meier(t, e)
    assert (np.diff(surv) <= 1e-12).all() and surv[-1] >= 0 and 7.0 in times
    due = timing_backtest.survival_due(np.array([0.0, 12.0]), times, surv, 60.0)
    assert np.isfinite(due).all() and (due >= 0).all()


def test_propensity_calibration_and_near_certain(data):
    _, lines, as_of = data
    cat = lines["category"].value_counts().index[0]
    r = propensity.backtest(lines, as_of, cat)
    assert r["available"]
    assert r["brier_calibrated"] <= r["brier_raw"] + 0.01
    assert propensity.near_certain(lines, as_of, cat, 1.01) == set()
    assert len(propensity.near_certain(lines, as_of, cat, 0.0)) > 0


def test_payload_hints_per_program(data):
    ds, lines, as_of = data
    a, b = lines["category"].value_counts().index[:2]
    pay = pd.DataFrame({"account_id": pd.Series(lines["account_id"].dropna().unique()[:40])})
    r = payload_hints.rules({})
    cmp = payload_hints.apply(pay, {"program": "complement", "complement": {"anchor": a},
                                    "offer": {"category": b, "discount_pct": 10}}, ds, lines, as_of, r)
    assert cmp["sku_hint"].iloc[0]
    rpl = payload_hints.apply(pay, {"program": "replenishment", "offer": {"category": a, "discount_pct": 0}},
                              ds, lines, as_of, r)
    assert rpl["routine_sku_in_stock"].dtype == bool and (rpl["routine_sku"] != "").any()
    dsc = payload_hints.apply(pay, {"program": "discovery", "offer": {"category": b, "discount_pct": 10}},
                              ds, lines, as_of, r)
    assert (dsc["brand_hint"] != "").all()
    bnd = payload_hints.apply(pay, {"program": "bundle", "bundle": {"anchor": a},
                                    "offer": {"category": b, "discount_pct": 10}}, ds, lines, as_of, r)
    assert (bnd["bundle_price"] < bnd["bundle_regular_price"]).all()
    off = payload_hints.apply(pay, {"program": "complement"}, ds, lines, as_of, {**r, "enabled": False})
    assert list(off.columns) == ["account_id"]
    assert "Petunjuk produk" in payload_hints.summary_line(cmp)


def test_routine_sku_picks_most_frequent():
    ts = pd.Timestamp("2026-05-01")
    rows = [{"account_id": "M1", "txn_id": f"T{i}", "category": "KOPI", "sku": "K1" if i < 3 else "K2", "qty": 1.0,
             "net_sales": 1.0, "ts": ts + pd.Timedelta(days=i * 7)} for i in range(4)]
    out = hints.routine_sku(pd.DataFrame(rows), "2026-07-01", "KOPI", ["M1"])
    assert out["M1"] == "K1"


def test_same_brand_boost():
    pairs = pd.DataFrame({"category": "X", "sku": ["A", "A"], "substitute": ["B", "C"], "score": [1.0, 1.0],
                          "members_both": 10, "same_basket": 0})
    products = pd.DataFrame({"sku": ["A", "B", "C"], "brand": ["P", "P", "Q"], "category": "X"})
    out = sbs.brand_boost(pairs, products, 0.5).set_index("substitute")
    assert out.loc["B", "score"] > out.loc["C", "score"] and out.loc["B", "same_brand"]
    assert not sbs.brand_boost(pairs, None, 0.5)["same_brand"].any()


def test_holiday_flags_mark_eid_week():
    f = week_flags(pd.DatetimeIndex(["2026-03-16", "2026-06-01", "2026-12-21"]))
    assert f[0, 2] == 1 and f[1].sum() == 0 and f[2, 3] == 1


def test_demand_compares_gbm_holiday_and_sku(data):
    _, lines, as_of = data
    res, out = demand_service.run(lines, as_of, n_skus=10)
    assert {"ridge_holiday", "gbm"} <= set(res["wape"])
    assert res["sku"]["series"] > 0 and len(res["sku_forecast"])
