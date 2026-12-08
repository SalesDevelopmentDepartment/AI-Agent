import pandas as pd
import pytest

from hp.application import demand_service, foundation_service, substitute_service
from hp.domain.insight import merch_store
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.synthetic import generator as synthetic

T0 = "2026-04-06"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return {**ds, "stock_date": pd.Timestamp(T0)}, lines


def test_category_out_share_counts_ranged_skus():
    have = pd.DataFrame({"store_id": ["S1", "S1", "S2"], "sku": ["A", "B", "A"]})
    out = pd.DataFrame({"store_id": ["S1"], "sku": ["B"]})
    r = merch_store.category_out_share(have, out, pd.Series({"A": "C", "B": "C"})).set_index("store_id")
    assert r.loc["S1", "out_share"] == 0.5 and r.loc["S1", "ranged_skus"] == 2 and r.loc["S2", "out_share"] == 0.0


def test_store_availability_flags_favorites_out_at_home(world):
    ds, lines = world
    av = merch_store.store_availability(lines, ds["accounts"], ds["stockout"], T0)
    assert len(av) > 0 and av["share_out"].between(0, 1).all()
    assert (av["value_out_per_day_rp"] <= av["value_per_day_rp"] + 1e-6).all()
    assert av["pairs_out"].sum() > 0 and av["value_out_per_day_rp"].is_monotonic_decreasing


def test_store_report_includes_stock_when_available(world):
    ds, lines = world
    files, meta = foundation_service.run_store(lines, ds["accounts"], T0, ds)
    assert "store_ops__favorite_availability.csv" in files and "out_share" in files["store_ops__local_opportunities.csv"]
    assert "Favorit member yang kosong per toko" in meta["report"] and 0 < meta["favorite_share_out"] < 1
    files, meta = foundation_service.run_store(lines, ds["accounts"], T0)
    assert "store_ops__favorite_availability.csv" not in files and "SKU kosong" not in meta["report"]


def test_lost_demand_sums_recent_sales_of_skus_now_out(world):
    ds, lines = world
    lost = demand_service.lost_demand(lines, ds["stockout"], T0)
    assert len(lost) > 0 and (lost["units_per_day"] > 0).all() and lost["value_per_day_rp"].is_monotonic_decreasing
    md = demand_service.lost_lines(lost)
    assert "## Permintaan tertahan karena stok kosong" in md
    assert demand_service.lost_demand(lines, None, T0).empty and demand_service.lost_lines(lost.iloc[:0]) == []


def test_substitutes_carry_product_names():
    alts = pd.DataFrame({"account_id": ["a"], "category": ["C"], "sku": ["X"], "substitute": ["Y"], "score": [1.0],
                         "alt_rank": [1]})
    products = pd.DataFrame({"sku": ["X", "Y"], "name": ["Susu A", "Susu B"]})
    out = substitute_service.with_names(alts, products)
    assert out.loc[0, "sku_name"] == "Susu A" and out.loc[0, "substitute_name"] == "Susu B"
    assert "sku_name" not in substitute_service.with_names(alts, products.drop(columns="name"))


def test_stores_with_most_skus_out_are_flagged_and_skipped_by_avr():
    from hp.domain.availability import recovery
    have = pd.DataFrame({"store_id": ["S1"] * 8 + ["S2"], "sku": [f"k{i}" for i in range(8)] + ["k0"]})
    out = pd.DataFrame({"store_id": ["S1", "S2", "S2", "S2"], "sku": ["k9", "k1", "k2", "k3"]})
    odd = merch_store.odd_store_shares(have, out)
    assert list(odd.index) == ["S2"] and odd["S2"] == 0.75
    assert recovery.odd_stores(have, out, 0.5) == ["S2"] and recovery.odd_stores(have, None, 0.5) == []


def test_store_report_lists_odd_stores(world):
    ds, lines = world
    sku = ds["store_sku"][ds["store_sku"]["store_id"] == ds["store_sku"]["store_id"].iloc[0]]
    out = pd.concat([ds["stockout"], sku.assign(store_id=sku["store_id"])]).drop_duplicates()
    have = ds["store_sku"][ds["store_sku"]["store_id"] != sku["store_id"].iloc[0]]
    files, meta = foundation_service.run_store(lines, ds["accounts"], T0, {**ds, "stockout": out, "store_sku": have})
    assert meta.get("odd_stores") == [sku["store_id"].iloc[0]] and "data stok tidak wajar" in meta["report"]


def test_members_of_inactive_store_move_to_their_recent_active_store():
    from hp.domain.customer import home_store
    acc = pd.DataFrame({"account_id": pd.array(["a", "b", "c"], dtype="string"), "home_store_id": ["S9", "S9", "S1"]})
    ts = pd.to_datetime(["2026-03-01", "2026-03-05", "2026-03-09", "2026-03-02", "2026-03-03"])
    lines = pd.DataFrame({"account_id": ["a", "a", "a", "c", "c"], "store_id": ["S2", "S2", "S3", "S1", "S9"], "ts": ts})
    out, moved = home_store.reassign(acc, lines, ["S9"], T0)
    assert moved == 1 and out["home_store_id"].tolist() == ["S2", "S9", "S1"]
    same, n = home_store.reassign(acc, lines, [], T0)
    assert n == 0 and same is acc
