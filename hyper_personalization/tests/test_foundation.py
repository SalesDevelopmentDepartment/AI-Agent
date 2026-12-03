import numpy as np
import pandas as pd
import pytest

from hp.application import foundation_service as fs
from hp.domain.customer import affinity, clustering, clv, propensity
from hp.domain.insight import merch_store
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.synthetic import generator as synthetic

AS_OF = pd.Timestamp("2026-06-01")


def _line(acct, txn, cat, day, sales=10000.0):
    ts = pd.Timestamp("2026-01-05") + pd.Timedelta(days=day)
    return {"account_id": acct, "txn_id": txn, "category": cat, "sku": cat + "-1", "qty": 1.0, "net_sales": sales,
            "contribution": sales * 0.2, "ts": ts, "date": ts.normalize(), "store_id": "S1"}


def test_relations_separate_complements_from_substitutes():
    rows, t = [], 0
    for m in range(60):
        for week in range(10):
            rows += [_line(f"M{m}", f"T{t}", "ROTI", 7 * week), _line(f"M{m}", f"T{t}", "SELAI", 7 * week)]
            rows.append(_line(f"M{m}", f"U{t}", "KOPI-A" if week % 2 else "KOPI-B", 7 * week + 3))
            t += 1
    for m in range(60, 120):
        rows.append(_line(f"M{m}", f"V{m}", "SABUN", 5))
    rel = affinity.category_relations(pd.DataFrame(rows), AS_OF, min_members=10).set_index(["category_a", "category_b"])
    assert rel.loc[("ROTI", "SELAI"), "relation"] == affinity.COMPLEMENT
    assert rel.loc[("KOPI-A", "KOPI-B"), "relation"] == affinity.SUBSTITUTE
    top = affinity.member_affinity(pd.DataFrame(rows), AS_OF)
    assert top.groupby("account_id")["share"].sum().round(6).le(1).all()


def test_frequency_drop_and_value_forecast():
    rows = []
    for d in range(0, 275, 7):
        rows.append(_line("TURUN", f"A{d}", "KOPI", d))
        rows.append(_line("TETAP", f"B{d}", "KOPI", d))
    for d in range(275, 365, 7):
        rows.append(_line("TETAP", f"C{d}", "KOPI", d))
    lines = pd.DataFrame(rows)
    as_of = pd.Timestamp("2026-01-05") + pd.Timedelta(days=365)
    ch = clv.frequency_change(lines, as_of).set_index("account_id")
    assert bool(ch.loc["TURUN", "declining"]) and not bool(ch.loc["TETAP", "declining"])
    v = clv.value_forecast(lines, as_of).set_index("account_id")
    assert v.loc["TETAP", "value_forecast"] > v.loc["TURUN", "value_forecast"]
    assert v.loc["TURUN", "p_alive"] < v.loc["TETAP", "p_alive"]


def test_logistic_fit_and_auc():
    rng = np.random.default_rng(1)
    df = pd.DataFrame({f: rng.normal(size=2000) for f in propensity.FEATURES})
    df["y"] = (rng.random(2000) < 1 / (1 + np.exp(-2 * df["affinity"]))).astype(float)
    m = propensity.fit(df)
    assert propensity.auc(df["y"], propensity.predict(m, df)) > 0.75
    assert propensity.auc(np.array([1, 0, 1, 0]), np.array([0.9, 0.1, 0.8, 0.2])) == 1.0


def test_kmeans_recovers_clear_groups():
    rng = np.random.default_rng(3)
    X = np.vstack([rng.normal(0, 0.1, (50, 2)), rng.normal(5, 0.1, (50, 2))])
    _, lab = clustering.kmeans(X, 2)
    assert len(set(lab[:50])) == 1 and lab[0] != lab[-1] and clustering.separation(X, lab) > 0.95


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, _ = prepare_lines(ds["lines"], ds["products"])
    return ds, lines


def test_services_produce_reports(data):
    ds, lines = data
    files, meta = fs.run_affinity(lines, AS_OF)
    assert "AFF" in meta["report"] and len(files["app_team__member_affinity_RESTRICTED.csv"])
    t = fs.run_timing(lines, AS_OF)
    assert t["available"] and set(t["mae_days"]) == {"shrunk", "raw", "population", "survival"}
    _, c = fs.run_clv(lines, AS_OF)
    assert c["backtest"]["available"] and "CLV" in c["report"]
    p = fs.run_propensity(lines, AS_OF, n_categories=2)
    assert p["tested"] == 2 and "subsidi" in p["report"]
    _, s = fs.run_segments(lines, AS_OF)
    assert 0 <= s["stability_kmeans"] <= 1 and len(s["profiles"]) == 6
    files, m = fs.run_merch(lines, AS_OF)
    ch = files["merchandising__category_changes.csv"]
    assert (ch["penetration_recent"].between(0, 1)).all() and m["alerts"] <= len(ch)
    files, st = fs.run_store(lines, ds["accounts"], AS_OF)
    assert st["stores"] > 0 and (files["store_ops__local_opportunities.csv"]["index"] > 0).all()
    assert merch_store.category_changes(lines.iloc[:0], AS_OF).empty


def test_merch_breakdown_by_division_and_segment(data):
    ds, lines = data
    products = ds["products"].assign(division=ds["products"]["category"].str[:3])
    files, meta = fs.run_merch(lines, AS_OF, products)
    assert len(files["merchandising__division_changes.csv"]) and "division" in files["merchandising__division_changes.csv"]
    assert "Per divisi" in meta["report"] and isinstance(meta["top"], list)
    seg = pd.Series("A", index=lines["account_id"].dropna().astype(str).unique())
    cats = lines["category"].value_counts().index[:2].tolist()
    b = merch_store.segment_breakdown(lines, AS_OF, cats, seg)
    assert set(b["segment"]) == {"A"} and set(b["category"]) <= set(cats)
