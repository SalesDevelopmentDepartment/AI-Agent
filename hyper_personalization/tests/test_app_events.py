import pandas as pd
import pytest

from hp.application import app_event_service
from hp.domain.exposure import app_events
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage

SECRET = b"s"


class FakeCon:
    def __init__(self, store):
        self.store = store

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params):
        key = params[-1]
        self.rowcount = 0 if key in self.store else 1
        self.store[key] = params

    def commit(self):
        pass

    def close(self):
        pass


def _engine(tmp_path):
    st = FileEngineStorage(tmp_path / "eng")
    run = tmp_path / "eng" / "launch"
    run.mkdir()
    pd.DataFrame({"account_id": ["A1", "A2"], "voucher_id": ["V-1", "V-2"], "experiment_id": "E1"}).to_csv(
        run / "app_team__offer_payload_RESTRICTED.csv", index=False)
    st.save_state({"contacts": [{"run": str(run), "ref": "E1", "start": "2026-12-01", "end": "2026-12-14", "n": 2}]})
    return st


def test_import_validates_maps_and_is_idempotent(tmp_path):
    st = _engine(tmp_path)
    raw = pd.DataFrame({"voucher_id": ["V-1", "V-2", "V-9", "V-1", "V-2"],
                        "event_type": ["viewed", "delivered", "viewed", "clicked", "viewed"],
                        "event_ts": ["2026-12-02T09:00:00+07:00", "2026-12-02T08:00:00+07:00", "2026-12-02T09:00:00+07:00",
                                     "2026-12-02T09:00:00+07:00", "2026-12-02 09:00:00"],
                        "channel": ["push", "in_app_offer", "push", "push", "push"],
                        "event_key": ["k1", "k2", "k3", "k4", "k5"]})
    store = {}
    res = app_event_service.import_events(raw, [st], SECRET, lambda: FakeCon(store))
    assert res["valid"] == 2 and res["inserted"] == 2 and res["rejected"] == 3
    assert set(res["rejected_reasons"]) == {"voucher_tidak_dikenal", "event_type_tidak_dikenal", "waktu_tidak_valid"}
    again = app_event_service.import_events(raw, [st], SECRET, lambda: FakeCon(store))
    assert again["inserted"] == 0 and again["duplicates"] == 2
    row = store["app|k1"]
    assert row[0] == "E1" and row[1] != "A1" and row[3] == "viewed"


def test_missing_columns_rejected():
    with pytest.raises(ValueError):
        app_events.validate(pd.DataFrame({"voucher_id": ["V-1"]}), pd.DataFrame(columns=["voucher_id"]))
