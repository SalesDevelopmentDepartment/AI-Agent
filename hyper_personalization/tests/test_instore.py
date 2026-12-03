import pandas as pd

from hp.application import pos_service
from hp.domain.instore.receipt import message
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage


def _payload(valid_from, valid_to, **extra):
    return pd.DataFrame([{"account_id": "A1", "voucher_id": "V-1", "experiment_id": "E1", "category": "023-FRUIT",
                          "discount_pct": 5, "valid_from": valid_from, "valid_to": valid_to, **extra}])


def test_receipt_messages_follow_offer_type():
    base = {"category": "023-FRUIT", "valid_to": "2026-06-14", "discount_pct": 5}
    assert "Voucher 5% untuk fruit" in message(pd.Series(base))
    assert "poin 3%" in message(pd.Series({**base, "discount_pct": 3, "benefit": "points"}))
    assert "Waktunya belanja" in message(pd.Series({**base, "discount_pct": 0}))
    assert "dibeli bersama" in message(pd.Series({**base, "bundle_with": "022-VEGETABLE"}))
    assert "semua kategori" in message(pd.Series({**base, "category": "semua_kategori", "max_discount_rp": 25000}))


def test_active_offers_merge_states_and_filter_validity(tmp_path):
    out = {}
    for name, vf, vt in (("promotion", "2026-06-01", "2026-06-14"), ("winback", "2026-05-01", "2026-05-14")):
        st = FileEngineStorage(tmp_path / name)
        run = st.new_run(pd.Timestamp(vf), "plan")
        st.write(run, {pos_service.PAYLOAD: _payload(vf, vt, voucher_id=f"V-{name}")})
        st.save_state({"contacts": [{"run": run}]})
        out[name] = st
    offers = pos_service.active_offers(out, "2026-06-05")
    assert list(offers["source"]) == ["promotion"] and offers.loc[0, "receipt_message"]
    assert list(offers.columns) == pos_service.COLUMNS
    assert pos_service.active_offers(out, "2026-07-01").empty
