import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application import substitute_service
from hp.domain.sales.transactions import prepare_lines
from hp.domain.substitute import pairs as sbs
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
R = substitute_service.rules(GOV)
AS_OF = pd.Timestamp("2026-06-01")


def _lines():
    rows, t = [], 0
    for m in range(30):
        for week in range(8):
            sku = "KOPI-A" if week % 2 == 0 else "KOPI-B"
            rows.append({"account_id": f"M{m}", "txn_id": f"T{t}", "sku": sku, "category": "KOPI", "qty": 1.0,
                         "ts": pd.Timestamp("2026-03-02") + pd.Timedelta(days=7 * week)})
            rows.append({"account_id": f"M{m}", "txn_id": f"T{t}", "sku": "GULA", "category": "KOPI", "qty": 1.0,
                         "ts": pd.Timestamp("2026-03-02") + pd.Timedelta(days=7 * week)})
            t += 1
    df = pd.DataFrame(rows)
    df["date"] = df["ts"].dt.normalize()
    return df


def test_pairs_prefer_alternated_skus_over_co_bought():
    p = sbs.substitute_pairs(_lines(), AS_OF, min_both=5)
    a = p[p["sku"] == "KOPI-A"].set_index("substitute")["score"]
    assert a["KOPI-B"] > a.get("GULA", 0.0)
    fav = sbs.favourite_skus(_lines(), AS_OF)
    alt = sbs.alternatives(fav, p, k=1)
    assert set(alt.loc[alt["sku"] == "KOPI-A", "substitute"]) == {"KOPI-B"}
    assert sbs.alternatives(fav, p, k=1, unavailable={"KOPI-B"}).query("sku == 'KOPI-A'")["substitute"].ne("KOPI-B").all()


@pytest.fixture(scope="module")
def lines():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    return prepare_lines(ds["lines"], ds["products"])[0]


def test_recommend_and_backtest_report(lines):
    alts = substitute_service.recommend(lines, AS_OF, R)
    assert len(alts) and alts.groupby(["account_id", "sku"]).size().max() <= R["k"]
    assert (alts["sku"] != alts["substitute"]).all()
    res = substitute_service.backtest(lines, AS_OF, R)
    assert res["available"] and 0 <= res["hit_rate"] <= 1 and res["switch_events"] > 0
    assert "SBS" in substitute_service.report(res)
