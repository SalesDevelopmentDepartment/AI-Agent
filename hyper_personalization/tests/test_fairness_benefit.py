import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import fairness_service
from hp.application.decision_engine import DecisionEngine
from hp.domain.fairness.benefit import _chi2_sf, group_effects, heterogeneity
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.web.assurance_view import assurance

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
BASE["offer"]["unit"] = "category"
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}


def _outcomes(n=4000, harm_region="Timur", seed=3):
    rng = np.random.default_rng(seed)
    ids = [f"A{i}" for i in range(n)]
    region = rng.choice(["Barat", "Tengah", harm_region], n)
    z = rng.integers(0, 2, n)
    x = rng.normal(100000, 20000, n)
    effect = np.where(region == harm_region, -40000.0, 15000.0)
    y = 0.8 * x + z * effect + rng.normal(0, 10000, n)
    out = pd.DataFrame({"account_id": ids, "s_flag": 1, "z_offer": z, "x": x, "y": y, "k": 0.0})
    attrs = pd.DataFrame({"account_id": ids, "region": region})
    return out, attrs


def test_chi_square_tail_matches_known_values():
    assert _chi2_sf(3.841, 1) == pytest.approx(0.05, abs=1e-3)
    assert _chi2_sf(5.991, 2) == pytest.approx(0.05, abs=1e-3)
    assert _chi2_sf(0.0, 3) == 1.0


def test_harmed_group_is_flagged_and_heterogeneity_detected():
    out, attrs = _outcomes()
    r = fairness_service.benefit_report(attrs, out, {"min_group_size": 100})
    t = r["table"].set_index("group")
    assert t.loc["Timur", "flagged"] and not t.loc["Barat", "flagged"]
    assert t.loc["Timur", "effect_net"] < 0 < t.loc["Barat", "ci_low"]
    assert r["heterogeneity"]["Region"]["p_value"] < 0.001 and len(r["flags"]) == 1
    assert any("Kelompok dirugikan" in x for x in fairness_service.benefit_lines(r))


def test_equal_effects_are_not_flagged():
    out, attrs = _outcomes(harm_region="Barat")
    out["y"] = 0.8 * out["x"] + out["z_offer"] * 15000.0 + np.random.default_rng(1).normal(0, 10000, len(out))
    t = group_effects(out.merge(attrs, on="account_id"), "region")
    assert not t.empty and heterogeneity(t)["p_value"] > 0.01
    assert not fairness_service.benefit_report(attrs, out, {"min_group_size": 100})["flags"]


def test_small_groups_are_not_flagged():
    out, attrs = _outcomes(n=150)
    r = fairness_service.benefit_report(attrs, out, {"min_group_size": 1000})
    assert not r["flags"] and not r["table"]["flagged"].any()


def test_engine_reports_benefit_by_group_at_evaluation(tmp_path):
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])

    def harm(df):
        df = df.copy()
        df["y"] = df["y"] - df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
        return df

    gov = {**GOV, "fairness": {**GOV["fairness"], "min_group_size": 20}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), gov, b"fai-benefit")
    eng.step(ds, lines, info, "2026-04-06", harm)
    a = eng.state["active"]
    r = eng.step(ds, lines, info, a["c1_end"], harm)
    assert r["action"] == "DECISION"
    b = eng.state["fairness_benefit"]
    assert b["experiment_id"] == a["experiment_id"] and b["table"] and b["flags"]
    assert (Path(r["dir"]) / "data_science__fairness_benefit.csv").exists()
    assert "Dampak per kelompok" in (Path(r["dir"]) / "data_science__evaluation_report.md").read_text(encoding="utf-8")
    assert assurance(tmp_path)["fairness_benefit"]["n_targeted"] == b["n_targeted"]
    assert any(e["event"] == "FAIRNESS_BENEFIT" for e in assurance(tmp_path)["events"])
