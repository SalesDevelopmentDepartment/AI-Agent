import copy
import json
from pathlib import Path

import pandas as pd
import pytest

from hp.application import supplier_planning
from hp.application.decision_engine import DecisionEngine
from hp.domain.sales.transactions import prepare_lines
from hp.domain.supplier import sku_promo
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic

ROOT = Path(__file__).resolve().parents[1]
SUP = json.loads((ROOT / "config/supplier_config.json").read_text(encoding="utf-8"))
GOV = json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8"))
LOOSE = {**GOV, "min_plausible_effect_to_mde": 0.0, "upper_bound_gate": False, "sup_ml": {"enabled": False}}
AS_OF = pd.Timestamp("2026-06-01")


@pytest.fixture(scope="module")
def data():
    ds = synthetic.generate(n_accounts=2500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    cat = lines.groupby("category")["contribution"].sum().idxmax()
    code = ds["products"].loc[ds["products"]["category"] == cat, "supplier"].value_counts().index[0]
    return ds, lines, info, code


def _promo(code, discount=15, **kw):
    return {"promo_id": "SP-1", "supplier": "PT Contoh", "supplier_code": code, "discount_pct": discount,
            "valid_from": "2026-05-01", "valid_to": "2026-06-30", **kw}


def _cfg(promo):
    return {**SUP, "supplier": {"promos": [promo]}}


def test_active_promos_filter_by_date():
    promos = [{"valid_from": "2026-05-01", "valid_to": "2026-05-31"}, {"valid_from": "2026-06-01", "valid_to": "2026-06-30"}]
    assert supplier_planning.active_promos(promos, AS_OF) == [promos[1]]


def test_no_promo_or_category_only_promo_means_no_go(data):
    ds, lines, _, _ = data
    p = supplier_planning.plan_cycle(ds, lines, SUP, LOOSE, AS_OF, b"sup", {}, [])
    assert p["status"] == "NO_GO" and p["reasons"] == [supplier_planning.NO_PROMO]
    cat_only = {"promo_id": "C", "supplier": "X", "category": "coffee", "discount_pct": 10, "funded_share": 0.5,
                "valid_from": "2026-05-01", "valid_to": "2026-06-30"}
    p = supplier_planning.plan_cycle(ds, lines, _cfg(cat_only), LOOSE, AS_OF, b"sup", {}, [])
    assert p["status"] == "NO_GO" and p["reasons"] == [supplier_planning.NO_SKUS]


def test_promo_covers_only_the_suppliers_skus(data):
    ds, lines, _, code = data
    t = sku_promo.terms(lines, AS_OF, _promo(code), ds["products"], 0.05)
    own = set(ds["products"].loc[ds["products"]["supplier"] == code, "sku"])
    assert len(t) and set(t.index) <= own


def test_margin_gate_per_sku_uses_cost_and_funding(data):
    ds, lines, _, code = data
    none = sku_promo.terms(lines, AS_OF, _promo(code, 30), ds["products"], 0.05)
    rp = sku_promo.terms(lines, AS_OF, _promo(code, 30, funding_rp_per_unit=5000), ds["products"], 0.05)
    share = sku_promo.terms(lines, AS_OF, _promo(code, 30, funded_share=1.0), ds["products"], 0.05)
    r = none.iloc[0]
    assert r["margin_after"] == pytest.approx((r["price_after"] - r["unit_cost"]) / r["price_after"])
    assert (rp["margin_after"] > none["margin_after"]).all() and (share["funding_rp"] > 0).all()
    assert share["ok"].sum() >= none["ok"].sum()
    bad = none[~none["ok"]]
    if len(bad):
        fixed = sku_promo.terms(lines, AS_OF, _promo(code, 30, funding_rp_per_unit=bad["funding_needed_rp"].to_dict()),
                                ds["products"], 0.05)
        assert fixed.loc[bad.index, "margin_after"].min() >= 0.05 - 1e-9


def test_switch_is_offered_only_when_pepito_margin_does_not_drop(data):
    ds, lines, _, code = data
    t = sku_promo.terms(lines, AS_OF, _promo(code, 15, funded_share=0.5), ds["products"], 0.05)
    fr = sku_promo.assign(lines, AS_OF, t)
    assert {sku_promo.EXISTING, sku_promo.SWITCH} <= set(fr["source"])
    sw = fr[fr["source"] == sku_promo.SWITCH]
    usual = sku_promo.unit_economics(sku_promo._window(lines, AS_OF, 365))["unit_margin"]
    ok = sw[sw["reason"] == ""]
    assert (ok["sku"].map(t["unit_margin_after"]).to_numpy() >= ok["usual_sku"].map(usual).to_numpy() - 1e-9).all()
    bad = sw[sw["reason"] == sku_promo.SWITCH_LOWERS_MARGIN]
    assert (bad["sku"].map(t["unit_margin_after"]).to_numpy() < bad["usual_sku"].map(usual).to_numpy()).all()
    ex = fr[fr["source"] == sku_promo.EXISTING]
    assert ex["sku"].isin(set(t.index[t["ok"]])).all() and (ex["n_sku_days"] > 0).all()


def test_launch_sends_one_supplier_sku_per_member(data, tmp_path):
    ds, lines, info, code = data
    e = DecisionEngine(FileEngineStorage(tmp_path / "sup"), copy.deepcopy(_cfg(_promo(code, 5, funded_share=0.8))),
                       LOOSE, b"sup")
    r = e.step(ds, lines, info, AS_OF)
    assert r["action"] == "LAUNCH", r
    a = e.state["active"]
    run = Path(a["plan_dir"])
    pay = pd.read_csv(run / "app_team__offer_payload_RESTRICTED.csv")
    own = set(ds["products"].loc[ds["products"]["supplier"] == code, "sku"])
    assert (pay["supplier"] == "PT Contoh").all() and (pay["supplier_promo_id"] == "SP-1").all()
    assert pay["sku"].isin(own).all() and set(a["cfg"]["offer"]["skus"]) <= own
    assert e.state["registry"][-1]["promo"]["promo_id"] == "SP-1"
    assert "didanai supplier" in (run / "management__summary.md").read_text(encoding="utf-8")


def test_supplier_report_lists_tested_and_untested_promos(tmp_path):
    from hp.application import supplier_report
    from hp.application.engine.context import OUTCOME_FILE
    pd.DataFrame({"z_offer": [1, 1, 0]}).to_csv(tmp_path / OUTCOME_FILE, index=False)
    state = {"registry": [{"experiment_id": "SUP-1", "category": "P1", "status": "produksi",
                           "result": {"decision": "SCALE_UP_CONTROLLED", "est": 1500.0, "ci": [200.0, 2800.0]},
                           "evaluation": {"supplier_sales": {"est": 900.0, "total": 1800.0, "total_ci": [100.0, 3500.0]}},
                           "learning": {"supplier": "ABC", "promo_id": "P1", "funded_share": 0.5,
                                        "face_value_max": 10000.0, "outcomes_run": str(tmp_path)}}]}
    promos = [{"supplier": "ABC", "promo_id": "P1", "funded_share": 0.5},
              {"supplier": "XYZ", "promo_id": "P2", "funded_share": 0.3}]
    df = supplier_report.performance(state, promos)
    assert len(df) == 2 and df.loc[df["promo_id"] == "P1", "max_supplier_funding"].iloc[0] == 10000.0
    assert df.loc[df["promo_id"] == "P1", "sku_sales_total"].iloc[0] == 1800.0
    md = supplier_report.report(df)
    assert "ABC" in md and "belum diuji" in md and "lanjut ke produksi" in md and "Rp1.800" in md
