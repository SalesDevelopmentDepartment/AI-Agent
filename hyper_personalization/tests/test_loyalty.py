import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application import loyalty_planning
from hp.application.decision_engine import DecisionEngine
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
LOY = json.loads((ROOT / "config/loyalty_config.json").read_text(encoding="utf-8"))
LOY["offer"] = {k: v for k, v in {**LOY["offer"], "category": "coffee"}.items() if k not in ("unit", "benefit")}
LOY["windows"]["post_days"] = None
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False, "max_candidate_categories": 4}
AS_OF = pd.Timestamp("2026-06-01")


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=2500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_points_cost_counts_only_redeemed_share(data):
    ds, lines, _ = data
    full = {**LOOSE, "loyalty": {**GOV["loyalty"], "redemption_share": 1.0}}
    part = {**LOOSE, "loyalty": {**GOV["loyalty"], "redemption_share": 0.5}}
    a = pd.DataFrame(loyalty_planning.plan_cycle(ds, lines, LOY, full, AS_OF, b"loy", {}, [])["candidates"])
    b = pd.DataFrame(loyalty_planning.plan_cycle(ds, lines, LOY, part, AS_OF, b"loy", {}, [])["candidates"])
    a, b = a.dropna(subset=["upper_bound"]).set_index("category"), b.dropna(subset=["upper_bound"]).set_index("category")
    assert len(a) and set(a["discount_pct"]) <= set(GOV["loyalty"]["point_pct"])
    assert (b.loc[a.index, "upper_bound"] >= a["upper_bound"] - 1e-9).all()


def test_launch_awards_points_not_discount(data, tmp_path):
    ds, lines, info = data
    e = DecisionEngine(FileEngineStorage(tmp_path / "loy"), copy.deepcopy(LOY), LOOSE, b"loy")
    r = e.step(ds, lines, info, AS_OF)
    assert r["action"] == "LAUNCH", r
    run = Path(e.state["active"]["plan_dir"])
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv")
    base = pay["arm"] == "utama"
    assert base.any() and (pay.loc[base, "benefit"] == "points").all()
    assert (pay.loc[pay["arm"] == "voucher", "benefit"] == "discount").all() and (pay["arm"] == "voucher").any()
    assert "Poin" in (run / "management__summary.md").read_text(encoding="utf-8")
