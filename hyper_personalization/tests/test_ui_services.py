import copy
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import explain_service
from hp.application.governance_catalog import CATALOG, apply_overrides, coerce
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.config.governance_store import GovernanceStore
from hp.infrastructure.synthetic import generator

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
SECRET = b"ui-test"


def test_catalog_covers_governance_keys():
    keys = {c["key"] for c in CATALOG}
    assert keys <= set(GOV) | {"max_discount_liability_per_cycle_rp"}
    assert "assumed_max_category_lift" in keys


@pytest.mark.parametrize("key,value,expected", [
    ("allowed_discount_pct", "10, 5,5", [5, 10]),
    ("assumed_max_category_lift", "0.3", 0.3),
    ("max_candidate_categories", 12.0, 12),
    ("max_discount_liability_per_cycle_rp", "", None),
    ("exclude_ramadan_windows", 0, False),
])
def test_coerce(key, value, expected):
    assert coerce(key, value) == expected


def test_coerce_rejects_out_of_range_and_unknown():
    with pytest.raises(ValueError):
        coerce("assumed_max_category_lift", 5)
    with pytest.raises(KeyError):
        apply_overrides(GOV, {"tidak_ada": 1})


def test_governance_store_records_history(tmp_path):
    p = tmp_path / "gov.json"
    p.write_text(json.dumps(GOV), encoding="utf-8")
    store = GovernanceStore(p)
    assert store.save(dict(GOV), "tanpa perubahan", "tester") == {"saved": False, "changes": {}}
    r = store.save(apply_overrides(GOV, {"assumed_max_category_lift": 0.3}), "uji", "tester")
    assert r["saved"] and r["changes"]["assumed_max_category_lift"] == {"from": GOV["assumed_max_category_lift"], "to": 0.3}
    assert store.load()["assumed_max_category_lift"] == 0.3
    h = store.history()
    assert len(h) == 1 and h[0]["note"] == "uji" and h[0]["author"] == "tester"


def test_to_builtin_handles_numpy_and_nan():
    out = explain_service.to_builtin({"a": np.int64(3), "b": np.float64("nan"), "c": [np.bool_(True)], "d": pd.Timestamp("2026-01-02")})
    assert out == {"a": 3, "b": None, "c": [True], "d": "2026-01-02"}
    json.dumps(out)


@pytest.fixture(scope="module")
def world():
    ds = generator.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_lower_lift_reduces_ratio_and_plan_is_serializable(world):
    ds, lines, info = world
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False}
    a = explain_service.plan(ds, lines, copy.deepcopy(BASE), {**gov, "assumed_max_category_lift": 1.0}, "2026-04-06", SECRET, info=info)
    b = explain_service.plan(ds, lines, copy.deepcopy(BASE), {**gov, "assumed_max_category_lift": 0.3}, "2026-04-06", SECRET, info=info)
    g = explain_service.plan(ds, lines, copy.deepcopy(BASE), {**gov, "upper_bound_gate": True}, "2026-04-06", SECRET, info=info)
    json.dumps(a)
    ra = {r["category"]: r["detectability_ratio"] for r in a["candidates"] if r.get("detectability_ratio")}
    rb = {r["category"]: r["detectability_ratio"] for r in b["candidates"] if r.get("detectability_ratio")}
    rg = {r["category"]: r["detectability_ratio"] for r in g["candidates"] if r.get("detectability_ratio")}
    assert ra and all(math.isclose(rb[c], 0.3 * ra[c], rel_tol=1e-9) for c in ra)
    assert all(rg[c] <= ra[c] + 1e-9 for c in rg)
    detail = next(r for r in a["candidates"] if r.get("strata"))
    assert {"designs", "SE_theta_H", "z_final", "category_contribution_s1", "face_value"} <= set(detail)
    diff = explain_service.compare(a, b)
    assert len(diff) == len(b["candidates"])


def test_overview_funnel_is_consistent(world):
    ds, lines, info = world
    o = explain_service.overview(ds, lines, info, "2026-04-06", copy.deepcopy(BASE), GOV, SECRET)
    start = o["funnel"][0]["count"]
    drops = sum(-f["count"] for f in o["funnel"] if f["count"] < 0)
    eligible = next(f["count"] for f in o["funnel"] if f["step"] == "Eligible")
    assert start - drops == eligible
    json.dumps(o)
