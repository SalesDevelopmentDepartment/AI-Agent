import numpy as np
import pandas as pd

from hp.domain.recommendation import bia_holdout


def test_bia_holdout_detects_lift():
    rng = np.random.default_rng(1)
    t0 = pd.Timestamp("2026-06-01")
    rows, rec = [], []
    for i in range(400):
        acct, shown = f"A{i}", i % 2 == 0
        rec.append({"account_id": acct, "sku": "S1", "shown": shown})
        rows.append({"account_id": acct, "sku": "S9", "qty": 1.0, "contribution": 1000.0, "ts": t0 - pd.Timedelta(days=5)})
        if rng.random() < (0.6 if shown else 0.3):
            rows.append({"account_id": acct, "sku": "S1", "qty": 1.0, "contribution": 3000.0, "ts": t0 + pd.Timedelta(days=3)})
    r = bia_holdout.effect(pd.DataFrame(rows), pd.DataFrame(rec), t0, t0 + pd.Timedelta(days=14))
    assert r["available"] and r["shown"] == 200 and r["recommended_items_bought"]["ci"][0] > 0
    assert "holdout" in " ".join(bia_holdout.lines_md(r))
    assert not bia_holdout.effect(pd.DataFrame(rows), pd.DataFrame(rec).assign(shown=True), t0, t0)["available"]
