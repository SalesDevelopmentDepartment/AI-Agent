import json

import pandas as pd
import pytest

from hp.application import bia_backtest_service
from hp.domain.recommendation.backtest import _paired, backtest
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.web.assurance_view import bia_backtest

AS_OF = "2026-06-01"


@pytest.fixture(scope="module")
def lines():
    ds = synthetic.generate(n_accounts=800, seed=11)
    return prepare_lines(ds["lines"], ds["products"])[0]


@pytest.fixture(scope="module")
def result(lines):
    return backtest(lines, AS_OF)


def test_personal_list_beats_popularity_with_significant_gap(result):
    h = result["hit_rate"]
    assert result["available"] and result["beats_popular"]
    assert h["personal"] > h["popular"] and h["ci"][0] > 0 and h["n"] > h["n_accounts"]
    assert len(result["per_fold"]) == len(result["test_cutoffs"])


def test_half_life_is_chosen_on_earlier_periods_only(result):
    assert max(result["tuning_cutoffs"]) < min(result["test_cutoffs"])
    best = max(result["tuning_hit_rate"], key=result["tuning_hit_rate"].get)
    assert float(best) == result["half_life_days"]
    assert pd.Timestamp(result["test_cutoffs"][-1]) == pd.Timestamp(AS_OF) - pd.Timedelta(days=result["horizon_days"])


def test_data_after_as_of_is_ignored(lines, result):
    late = lines[lines["ts"] >= pd.Timestamp(AS_OF)].copy()
    late["sku"] = "SKU-FUTURE"
    again = backtest(pd.concat([lines, late], ignore_index=True), AS_OF)
    assert again["hit_rate"] == result["hit_rate"]


def test_short_history_is_reported_not_guessed(lines):
    r = backtest(lines, lines["ts"].min() + pd.Timedelta(days=20))
    assert r["available"] is False and r["reason"]
    assert "tidak dapat dijalankan" in bia_backtest_service.report(r)


def test_clustered_se_accounts_for_repeated_members():
    rows = pd.DataFrame({"account_id": ["a", "a", "b", "b", "c", "c"], "x": [1, 1, 0, 0, 1, 1], "y": [0.0] * 6})
    clustered = _paired(rows, "x", "y")
    naive = rows["x"].std(ddof=0) / len(rows) ** 0.5
    assert clustered["n_accounts"] == 3 and clustered["se"] > naive


def test_ui_reads_saved_backtest(tmp_path, result):
    state = tmp_path / "shadow"
    state.mkdir()
    assert bia_backtest(state)["available"] is False
    (tmp_path / "backtest").mkdir()
    (tmp_path / "backtest" / bia_backtest_service.RESULT_FILE).write_text(json.dumps(result), encoding="utf-8")
    assert bia_backtest(state)["half_life_days"] == result["half_life_days"]
    assert "mengalahkan" in bia_backtest_service.report(result)


def test_engine_tunes_half_life_and_uses_it_in_app_pack(tmp_path, lines):
    from hp.application.engine import bia_tuning
    from hp.application.engine.context import EngineContext
    from hp.domain.engine.state import new_state
    from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
    ctx = EngineContext(FileEngineStorage(tmp_path), {}, {}, b"s", state=new_state())
    first = bia_tuning.current(ctx, lines, AS_OF)
    assert first["available"] and first["half_life_days"] == backtest(lines, AS_OF)["half_life_days"]
    assert bia_tuning.current(ctx, lines, pd.Timestamp(AS_OF) + pd.Timedelta(days=7)) is first
    assert len([h for h in ctx.state["history"] if h["event"] == "BIA_TUNED"]) == 1
    ctx.storage.save_state(ctx.state)
    assert bia_backtest(tmp_path)["source"] == "mesin"
    later = bia_tuning.current(ctx, lines, pd.Timestamp(AS_OF) + pd.Timedelta(days=28))
    assert later["as_of"] != first["as_of"]
    (tmp_path / "short").mkdir()
    short = EngineContext(FileEngineStorage(tmp_path / "short"), {}, {}, b"s", state=new_state())
    assert bia_tuning.current(short, lines, lines["ts"].min() + pd.Timedelta(days=20))["half_life_days"] == 30.0
