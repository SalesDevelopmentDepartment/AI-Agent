import json
import time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from hp.application import winback_explain
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.web.engines.winback import WinbackEngineApp

ROOT = Path(__file__).resolve().parents[1]
WB = json.loads((ROOT / "config/winback_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "wbk_ml": {"enabled": False}}
AS_OF = pd.Timestamp("2026-06-01")


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=2500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_audience_funnel_and_recency_are_consistent(data):
    ds, lines, info = data
    a = winback_explain.audience(ds, lines, info, AS_OF, WB, GOV, b"wb")
    f = {x["step"]: x["count"] for x in a["funnel"]}
    eligible = f["Mulai menjauh (eligible)"]
    assert a["funnel"][0]["count"] == len(ds["accounts"])
    assert a["funnel"][0]["count"] + sum(x["count"] for x in a["funnel"] if x["count"] < 0) == eligible
    assert sum(b["eligible"] for b in a["recency"]) == eligible
    assert sum(b["target"] for b in a["recency"]) == f["Terpilih targeting (S=1)"]


def test_plan_view_is_plain_records(data):
    ds, lines, info = data
    p = winback_explain.plan(ds, lines, info, AS_OF, WB, GOV, b"wb")
    json.dumps(p)
    assert p["status"] in ("GO", "NO_GO", "POSTPONE") and isinstance(p["candidates"], list)
    assert p["max_discount_rp"] == GOV["winback"]["max_discount_rp"] and p["upper_bound_gate"] is True


def test_app_waits_for_shared_data_and_serves_routes(data, tmp_path):
    ds, lines, info = data
    shared = SimpleNamespace(ds=None, lines=None, info=None, as_of=AS_OF, secret=b"wb", source="synthetic",
                             assume_app_consent=True, status={"state": "loading", "message": "Memuat data"},
                             governance=lambda: GOV)
    app = WinbackEngineApp(shared, str(ROOT / "config/winback_config.json"), str(tmp_path))
    app.start()
    with pytest.raises(RuntimeError):
        app.handle("GET", "plan", {}, {})
    shared.ds, shared.lines, shared.info = ds, lines, info
    shared.status = {"state": "ready", "message": "Siap"}
    for _ in range(300):
        if app.status["state"] in ("ready", "error"):
            break
        time.sleep(0.2)
    assert app.status["state"] == "ready", app.status
    st = app.handle("GET", "status", {}, {})
    assert st["headline"]["unit"] == "tingkat diskon" and st["audience"]["eligible"] > 0
    assert app.handle("GET", "engine", {}, {})["runs"] == []
    with pytest.raises(FileNotFoundError):
        app.handle("POST", "plan", {}, {})
