from types import SimpleNamespace

import pandas as pd

from hp.application.reports import proof_report
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.config.json_config import load_config
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.web.engines.program import ProgramEngineApp


def test_program_page_plan_audience_and_status(tmp_path):
    ds = synthetic.generate(n_accounts=1500, seed=4)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    gov = load_config("config/governance.json")
    src = SimpleNamespace(ds=ds, lines=lines, info=info, as_of=lines["ts"].max().normalize(), secret=b"t",
                          governance=lambda: gov, status={"state": "ready"}, source="synthetic", assume_app_consent=True)
    app = ProgramEngineApp("complement", src, "config/complement_config.json", str(tmp_path))
    p = app.plan()
    assert p["status"] in ("GO", "NO_GO", "POSTPONE") and "_cfg" not in p and isinstance(p["candidates"], list)
    a = app.audience()
    assert a["funnel"][0]["count"] == len(ds["accounts"])
    app.status = {"state": "ready", "message": "Siap"}
    st = app.handle("GET", "status", {}, {})
    assert st["state"] == "ready" and st["headline"]["candidates"] == len(p["candidates"])


def test_proof_report_renders_extra_programs():
    base = {"data_through": "2026-11-30", "seeds": 2, "horizon_days": 182, "starts": [], "detection": [],
            "scenarios": {}, "calibration": {"method": "x", "pooled_slope": 2.0, "pooled_cells": 10, "categories": {}}}
    md = proof_report.render({**base, "programs": {"complement": dict(base), "discovery": dict(base)}})
    assert "Mesin pelengkap (CMP)" in md and "Mesin discovery (DSC)" in md
