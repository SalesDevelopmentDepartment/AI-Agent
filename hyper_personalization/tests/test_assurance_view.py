import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application.decision_engine import DecisionEngine
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.sources.frames import FrameDeliverySource
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.web.assurance_view import assurance

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}
SECRET = b"assurance-view-test"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _big(df):
    df = df.copy()
    df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
    return df


def _no_member_ids(payload: dict, ds) -> bool:
    text = json.dumps(payload)
    ids = ds["accounts"]["account_id"].astype(str).head(200)
    return "account_id" not in text and not any(f'"{i}"' in text for i in ids if len(i) > 3)


def test_missing_state_is_reported(tmp_path):
    assert assurance(tmp_path) == {"available": False}


def test_running_experiment_shows_guardrail_funnel_fairness_and_registry(world, tmp_path):
    ds, lines, info = world
    delivery = FrameDeliverySource(None)
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET, delivery=delivery)
    eng.step(ds, lines, info, "2026-04-06")
    pay = eng.storage.read_frame(eng.state["active"]["plan_dir"], "app_team__offer_payload_RESTRICTED.csv")
    delivery.frame = pd.DataFrame({"voucher_id": pay["voucher_id"], "delivered": True, "attempts": 1})
    eng.step(ds, lines, info, "2026-04-09")
    d = assurance(tmp_path)
    a = d["active"]
    assert d["data"]["through"] == "2026-04-08" and not d["data"]["stale"]
    assert d["available"] and a["guardrail"]["checked"] and "stockout" in a["guardrail"]["unmonitored"]
    assert a["exposure"]["funnel"]["delivered_rate"] == pytest.approx(1.0) and "viewed" in a["exposure"]["unmonitored"]
    assert a["fairness"]["overall_access_rate"] > 0 and {"dimension", "access_rate"} <= set(a["fairness_table"][0])
    assert d["registry"][0]["status"] == "eksperimen" and "# Model card" in d["registry"][0]["card"]
    assert any(e["event"] == "FAIRNESS_CHECK" for e in d["events"])
    assert _no_member_ids(d, ds)
    json.dumps(d)


def test_production_shows_holdout_and_drift(world, tmp_path):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET)
    eng.step(ds, lines, info, "2026-04-06", _big)
    eng.step(ds, lines, info, eng.state["active"]["c1_end"], _big)
    since = pd.Timestamp(eng.state["production"][0]["since"])
    eng.step(ds, lines, info, since + pd.Timedelta(days=28))
    d = assurance(tmp_path)
    p = d["production"][0]
    assert p["guardrail"]["checked"] and set(p["guardrail"]["unmonitored"]) == {"stockout", "opt_out", "complaint"}
    assert p["rollouts"] >= 1 and p["drift"]["level"] in ("stabil", "waspada", "alert")
    assert p["holdout"] and p["holdout"][0]["verdict"] in ("POSITIVE", "NEGATIVE", "INCONCLUSIVE")
    assert d["portfolio"]["n_policies"] == 1 and d["portfolio"]["policies"][0]["experiment_id"] == p["experiment_id"]
    assert any(r["status"] == "produksi" and r["experiment_id"] == p["experiment_id"] for r in d["registry"])
    assert _no_member_ids(d, ds)
