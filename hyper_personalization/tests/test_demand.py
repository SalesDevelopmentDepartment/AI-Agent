import numpy as np
import pandas as pd
import pytest

from hp.application import demand_service
from hp.domain.demand import forecast as fc
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.synthetic import generator as synthetic

AS_OF = pd.Timestamp("2026-06-01")


def test_methods_and_wape():
    s = pd.Series(np.arange(1, 70, dtype=float), index=pd.date_range("2025-01-06", periods=69, freq="W-MON"))
    assert fc.seasonal_naive(s, 2)[0] == s.iloc[-52]
    assert fc.moving_average(s, 3).tolist() == [s.iloc[-4:].mean()] * 3
    r = fc.ridge(s, 4)
    assert len(r) == 4 and (r >= 0).all() and r[0] > s.iloc[-8]
    assert fc.wape(np.array([10.0, 10.0]), np.array([8.0, 12.0])) == pytest.approx(0.2)


@pytest.fixture(scope="module")
def lines():
    ds = synthetic.generate(n_accounts=800, seed=5)
    return prepare_lines(ds["lines"], ds["products"])[0]


def test_run_backtests_and_forecasts(lines):
    res, out = demand_service.run(lines, AS_OF, horizon_weeks=4)
    assert res["available"] and set(res["wape"]) == set(fc.METHODS) | {fc.GBM} and res["best"] in res["wape"]
    assert (out["week"] > fc.weekly(lines, AS_OF)["week"].max()).all() and out["week"].nunique() == 4
    assert (out["units_forecast"] >= 0).all()
    assert "WAPE" in demand_service.report(res)
