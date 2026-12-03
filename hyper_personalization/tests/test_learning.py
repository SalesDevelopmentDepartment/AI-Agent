import numpy as np
import pandas as pd

from hp.application import learning_service
from hp.domain.contact import fatigue, nba
from hp.domain.learning import bandit, effects, optimizer, uplift

SECRET = b"test-secret"


def _experiments(n=4000, seed=3):
    rng = np.random.default_rng(seed)
    seg = rng.choice(["Champions", "At Risk", "Loyal"], n)
    prog = rng.choice(["promotion", "complement"], n)
    z = rng.integers(0, 2, n)
    x = rng.gamma(2.0, 50000, n)
    lift = np.where((prog == "promotion") & (seg == "At Risk"), 20000.0,
                    np.where((prog == "complement") & (seg == "Loyal"), 15000.0, -2000.0))
    y = 0.8 * x + rng.normal(0, 20000, n) + z * lift
    return pd.DataFrame({"account_pid": [f"p{i}" for i in range(n)], "z_offer": z, "x": x, "y": y,
                         "k": z * 500.0, "program": prog, "segment": seg, "experiment_id": "E1",
                         "discount_pct": np.where(prog == "promotion", 10.0, np.nan),
                         "propensity": 0.5})


def test_segment_table_finds_best_action_per_segment():
    df = _experiments()
    t = effects.segment_table(df)
    w = effects.best_by_segment(t, ["promotion", "complement"], explore=0.1)
    assert w["At Risk"]["promotion"] > 0.9 and w["Loyal"]["complement"] > 0.9
    o = effects.ips(df, w, {"promotion": 0.5, "complement": 0.5})
    assert o["available"] and o["value_target"] > o["value_logged"]


def test_t_learner_qini_beats_random():
    df = _experiments(6000)
    hold = np.arange(len(df)) % 3 == 0
    r = uplift.compare(df, hold, {})
    assert r["available"] and r["qini_model"] > 0


def test_thompson_prefers_better_program_with_floor():
    est = pd.DataFrame({"program": ["a", "b"], "value": [5000.0, -1000.0], "se": [500.0, 500.0]})
    s = bandit.thompson_shares(est, {"a": 0.5, "b": 0.5}, floor=0.05)
    assert s["a"] > 0.9 and s["b"] >= 0.05 and abs(sum(s.values()) - 1) < 1e-6
    b = bandit.blend({"a": 0.5, "b": 0.5}, s, 0.25)
    assert b["a"] == 0.75 and b["b"] == 0.25


def test_knapsack_respects_budget_and_beats_greedy():
    opts = pd.DataFrame({"segment": ["A", "A", "B", "C"], "discount_pct": [5, 15, 10, 10], "members": 100,
                         "value": [60.0, 100.0, 55.0, 50.0], "cost": [40.0, 100.0, 50.0, 50.0]})
    plan = optimizer.discount_plan(opts, 100.0)
    assert plan["cost"].sum() <= 100.0 + 1e-9
    assert plan["value"].sum() >= optimizer.greedy(opts, 100.0)
    assert plan["value"].sum() == 115.0


def test_segment_weighted_allocation_is_stable():
    ids = [f"m{i}" for i in range(3000)]
    segs = ["X"] * 1500 + ["Y"] * 1500
    r = {"period_days": 91, "weights": {"promotion": 0.5, "complement": 0.5}}
    sw = {"X": {"promotion": 0.9, "complement": 0.1}}
    a = nba.allocate_by_segment(ids, segs, SECRET, "2026-06-01", r, ["promotion", "complement"], sw)
    b = nba.allocate_by_segment(ids, segs, SECRET, "2026-06-01", r, ["promotion", "complement"], sw)
    assert a.equals(b)
    x = a.iloc[:1500]
    assert (x["program"] == "promotion").mean() > 0.85 and set(x["propensity"].round(2)) <= {0.9, 0.1}
    assert abs((a.iloc[1500:]["program"] == "promotion").mean() - 0.5) < 0.06


def test_learn_end_to_end_and_report():
    df = _experiments()
    sizes = pd.Series({"Champions": 1000, "At Risk": 800, "Loyal": 900})
    res = learning_service.learn(df, {"nba": {"weights": {"promotion": 0.5, "complement": 0.5}}}, SECRET, sizes, 5e5)
    assert res["available"] and res["discount_plan"]["available"]
    md = learning_service.report(res)
    assert "IPS" in md and "Thompson" in md and "OPT" in md
    assert learning_service.policy_payload(res, "2026-06-01")["segment_weights"]
    assert not learning_service.learn(df.iloc[0:0], {}, SECRET)["available"]


def test_optout_by_frequency():
    acc = pd.DataFrame({"account_id": [f"a{i}" for i in range(100)],
                        "marketing_consent": [i % 10 != 0 for i in range(100)], "push_opt_in": True})
    contacts = pd.Series({f"a{i}": i % 6 for i in range(100)})
    r = fatigue.optout_by_frequency(acc, contacts)
    assert sum(b["members"] for b in r["buckets"]) == 100 and r["contacted"] > 0


def test_collect_reads_finished_experiments(tmp_path):
    import json
    from hp.application.engine.context import MAPPING_FILE, OUTCOME_FILE
    from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
    from hp.domain.sales.transactions import prepare_lines
    from hp.infrastructure.synthetic import generator as synthetic
    ds = synthetic.generate(n_accounts=300, seed=2)
    lines, _ = prepare_lines(ds["lines"], ds["products"])
    st = FileEngineStorage(tmp_path / "eng")
    plan, ev = tmp_path / "eng" / "plan", tmp_path / "eng" / "eval"
    plan.mkdir()
    ev.mkdir()
    ids = lines["account_id"].dropna().unique()[:50]
    pd.DataFrame({"account_id": ids, "account_pid": [f"p{i}" for i in range(50)]}).to_csv(plan / MAPPING_FILE, index=False)
    (plan / "nba_allocation.json").write_text(json.dumps({"propensity": 0.4, "programs": ["promotion", "complement"],
                                                          "segment_weights": {}}))
    pd.DataFrame({"account_pid": [f"p{i}" for i in range(50)], "z_offer": [i % 2 for i in range(50)], "y": 1.0,
                  "x": 1.0, "k": 0.0}).to_csv(ev / OUTCOME_FILE, index=False)
    st.save_state({"registry": [{"experiment_id": "E1", "registered_at": str(lines["ts"].max().date()),
                                 "learning": {"program": "promotion", "plan_dir": str(plan), "outcomes_run": str(ev),
                                              "discount_pct": 10}},
                                {"experiment_id": "E2", "registered_at": "2026-01-01", "learning": {}}]})
    df = learning_service.collect([st], lines)
    assert len(df) == 50 and set(df["program"]) == {"promotion"} and (df["propensity"] == 0.4).all()
    assert df["segment"].notna().all()


def test_executive_report_without_production(tmp_path):
    from hp.application import portfolio_service as ps
    from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
    from hp.domain.sales.transactions import prepare_lines
    from hp.infrastructure.synthetic import generator as synthetic
    ds = synthetic.generate(n_accounts=300, seed=2)
    lines, _ = prepare_lines(ds["lines"], ds["products"])
    as_of = lines["ts"].max().normalize()
    st = [FileEngineStorage(tmp_path / "a")]
    res = ps.cross_engine(st, lines, as_of, SECRET)
    assert not res["available"]
    c = ps.clv_summary(lines, as_of, SECRET)
    assert c["members"] > 0 and c["value_90d"] > 0
    md = ps.report(res, c, ps.optout(st, ds["accounts"], as_of))
    assert "CLV" in md and "Opt-out" in md
