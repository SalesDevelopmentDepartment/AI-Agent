import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application import ppi_service, sow_service
from hp.application.decision_engine import DecisionEngine
from hp.application.engine import ppi_status, sow_choice
from hp.domain.ml import return_propensity as rp
from hp.domain.preference import ppi
from hp.domain.sales.transactions import prepare_lines
from hp.domain.targeting import new_product
from hp.domain.wallet import sow
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
CMP = json.loads((ROOT / "config/complement_config.json").read_text(encoding="utf-8"))
T0 = "2026-04-06"
S = ppi_service.rules(GOV)["sow"]


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def test_wallet_compares_each_member_with_similar_members(world):
    _, lines, _ = world
    wl = sow_service.wallet(lines, T0, S)
    assert not wl.empty and wl.expected.shape == wl.actual.shape and (wl.gap >= 0).all().all()
    f = sow.features(wl, S["min_gap_share"])
    assert list(f.columns) == sow.COLS and f.notna().all().all()
    assert f["wallet_share"].between(0, 1).all() and f["gap_categories"].ge(0).all()
    top = sow.by_category(wl, 5)
    assert len(top) == 5 and top["gap_rp"].is_monotonic_decreasing


def test_wallet_sleeps_without_enough_members(world):
    _, lines, _ = world
    assert sow_service.wallet(lines, T0, {**S, "min_members": 10 ** 6}).empty
    assert sow_service.frame(lines, T0, {**S, "min_members": 10 ** 6}) is None
    assert sow_service.frame(lines, T0, {**S, "enabled": False}) is None


def test_shared_frame_joins_ppi_and_sow_with_neutral_fill(world):
    ds, lines, _ = world
    p = ppi_service.rules(GOV)
    f = ppi_service.shared(lines, ds["products"], T0, p)
    assert set(ppi.BASE + sow.COLS) <= set(f.columns) and f.notna().all().all()
    x = pd.DataFrame({"a": [1.0]}, index=pd.Index(["nobody"], name="account_id"))
    j = ppi.join(x, f)
    assert j.loc["nobody", "wallet_share"] == sow.NEUTRAL["wallet_share"]
    only = ppi_service.shared(lines, ds["products"], T0, {**p, "enabled": False})
    assert not set(ppi.BASE) & set(only.columns) and set(sow.COLS) <= set(only.columns)


def _toy(n=3000, seed=2):
    rng = np.random.default_rng(seed)
    base, gap = rng.normal(size=n), rng.normal(size=n)
    df = pd.DataFrame({c: rng.normal(size=n) for c in rp.FEATURES})
    df["interval_shrunk"] = base
    for c in ppi.BASE + sow.COLS:
        df[c] = rng.normal(size=n)
    df["wallet_gap_log"] = gap
    df["y"] = (rng.uniform(size=n) < 1 / (1 + np.exp(-(base + 2.0 * gap)))).astype(int)
    df["origin"] = np.arange(n) % 3
    return df


def test_sow_features_pass_their_own_gate():
    m, v = ppi_service.fit_best(_toy(), rp.FEATURES, rp.fit, rp.validate, {"min_auc": 0.5, "ppi": ppi_service.rules(GOV)})
    assert v["sow"]["used"] and not v["ppi"]["used"] and "wallet_gap_log" in m.hp_cols
    assert ppi_service.uses(m) and ppi_service.summary(v, "sow").startswith("fitur celah belanja (SOW) dipakai")


def test_discovery_can_use_gap_scores():
    share = pd.DataFrame({"A": [1.0, 0.0], "B": [0.0, 1.0], "C": [0.0, 0.0]}, index=["m1", "m2"])
    scores = pd.DataFrame({"A": [0.0, 5.0], "B": [3.0, 0.0], "C": [9.0, 1.0]}, index=["m1", "m2"])
    got = new_product.discovery_choice(share, None, ["m1", "m2"], None, scores).set_index("account_id")
    assert got["sku_category"].to_dict() == {"m1": "C", "m2": "A"}


def test_mix_puts_selected_members_on_sow_options_with_fallback():
    rule = pd.DataFrame({"account_id": ["a", "b", "c"], "sku_category": "R", "rank": 0, "source": "discovery"})
    mine = pd.DataFrame({"account_id": ["a", "b"], "sku_category": "S", "rank": 0, "source": "discovery"})
    out = sow.mix(rule, mine, ["a", "c"]).set_index("account_id")
    assert out.loc["a", "sku_category"] == "S" and out.loc["b", "sku_category"] == "R"
    assert out.loc["c", "sku_category"] == "R" and out["category_choice"].to_dict() == {
        "a": sow.SOW_ARM, "b": sow.RULE_ARM, "c": sow.SOW_ARM}


def test_backtest_compares_category_entry_per_member():
    ids = [f"m{i}" for i in range(100)]
    rule = pd.DataFrame({"account_id": ids, "sku_category": "R", "rank": 0, "source": "discovery"})
    mine = pd.DataFrame({"account_id": ids, "sku_category": "S", "rank": 0, "source": "discovery"})
    fut = pd.DataFrame({"account_id": ids[:40] + ids[:5], "category": ["S"] * 40 + ["R"] * 5})
    bt = sow.backtest(rule, mine, fut)
    assert bt["passes"] and bt["hit_sow"] == 0.4 and bt["hit_rule"] == 0.05 and bt["same"] == 0.0
    assert not sow.backtest(rule, mine, fut.iloc[:0])["passes"]


def _cmp_engine(tmp_path):
    cfg = copy.deepcopy(CMP)
    cfg["new_product"].update({"max_due_ratio": 99.0, "min_due_ratio": 0.0})
    gov = {**GOV, "min_plausible_effect_to_mde": 0.0, "nba": {**GOV["nba"], "enabled": False}}
    return DecisionEngine(FileEngineStorage(tmp_path), cfg, gov, b"np-test")


def test_category_choice_sleeps_then_wakes_as_challenger_slice(world, tmp_path, monkeypatch):
    ds, lines, info = world
    eng = _cmp_engine(tmp_path)
    d = sow_choice.attach(eng.ctx, ds, lines, pd.Timestamp(T0))
    st = sow_choice.state(eng.ctx)
    assert "backtest" in st and ("sow_choice" in d) == (st["stage"] != sow_choice.SLEEP)
    st.update(stage=sow_choice.SLEEP, checked=None)
    monkeypatch.setattr(sow_choice, "backtest", lambda *a, **k: {"available": True, "passes": True, "hit_sow": 0.3,
                                                                 "hit_rule": 0.2, "n": 100, "diff": 0.1, "same": 0.5,
                                                                 "ci": [0.05, 0.15], "as_of": T0})
    r = eng.step(ds, lines, info, T0)
    assert r["action"] == "LAUNCH", r
    assert sow_choice.state(eng.ctx)["stage"] == sow_choice.CHALLENGER
    mp = pd.read_csv(Path(eng.state["active"]["plan_dir"]) / "id_mapping_RESTRICTED.csv", dtype=str)
    assert set(mp["category_choice"]) == {sow.SOW_ARM, sow.RULE_ARM}
    assert 0.1 < (mp["category_choice"] == sow.SOW_ARM).mean() < 0.3
    res = {"arms": {sow.SOW_ARM: {"est": 900.0, "ci": [600.0, 1200.0], "n": 50},
                    sow.RULE_ARM: {"est": 400.0, "ci": [100.0, 700.0], "n": 200}}}
    sow_choice._decide(eng.ctx, res, eng.state["active"])
    assert sow_choice.state(eng.ctx)["stage"] == sow_choice.ADOPTED
    assert sow_choice.attach(eng.ctx, ds, lines, pd.Timestamp(T0), "production")["sow_choice"]["stage"] == "adopted"


def test_status_report_lists_wallet_and_model_use(world, tmp_path):
    ds, lines, _ = world
    eng = _cmp_engine(tmp_path)
    ppi_status.record(eng.ctx, ds, lines, T0)
    f = eng.ctx.state["sow"]["features"]
    assert f["awake"] and f["members"] > 500 and len(f["top"]) == 5
    a = {"ml": {"propensity": {"sow": {"available": True, "used": False, "auc_without": 0.7, "auc_with": 0.701}}}}
    md = ppi_status.report(eng.ctx, a)
    assert "## Celah belanja (SOW)" in md and any("SOW) tidak dipakai" in x for x in md)
    assert ppi_status.models(a["ml"], "sow")[0]["used"] is False
