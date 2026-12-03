import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application import journey_service
from hp.domain.journey import ranking
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
R = journey_service.rules(GOV)
AS_OF = pd.Timestamp("2026-06-01")


def test_ndcg_rewards_relevant_items_ranked_first():
    assert ranking.ndcg(["A", "B", "C"], {"A"}, 3) == 1.0
    assert ranking.ndcg(["B", "C", "A"], {"A"}, 3) == pytest.approx(0.5)
    assert ranking.ndcg(["B"], {"A"}, 3) == 0.0


def test_recent_share_weights_recent_spend_more():
    lines = pd.DataFrame({"account_id": ["a", "a"], "category": ["LAMA", "BARU"], "net_sales": [100.0, 100.0],
                          "ts": [pd.Timestamp("2026-01-10"), pd.Timestamp("2026-05-25")]})
    s = ranking.recent_share(lines, AS_OF, 30, 180)
    assert s.loc["a", "BARU"] > s.loc["a", "LAMA"] and s.loc["a"].sum() == pytest.approx(1.0)


@pytest.fixture(scope="module")
def lines():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    return prepare_lines(ds["lines"], ds["products"])[0]


def test_home_ranking_and_backtest_report(lines):
    rank = journey_service.home_ranking(lines, AS_OF, R)
    assert rank.groupby("account_id").size().max() <= R["k"] and (rank["rank"] >= 1).all()
    assert rank.groupby("account_id")["score"].apply(lambda s: s.is_monotonic_decreasing).all()
    res = journey_service.backtest(lines, AS_OF, R)
    k = R["k"]
    assert res["available"] and res["members"] > 0 and 0 <= res[f"ndcg@{k}_personal"] <= 1
    assert len(res["popular"]) == k
    md = journey_service.report(res)
    assert f"NDCG@{k}" in md and "event sesi App" in md
