import pandas as pd

from hp.domain.shared.identifiers import slug
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage


def test_slug_keeps_ids_safe_for_pos_and_folders():
    assert slug("011-DAIRY PRODUCT", upper=True) == "011-DAIRY-PRODUCT"
    assert slug(" Fruit & Veg / Lokal ", upper=True) == "FRUIT-VEG-LOKAL"
    assert slug("coffee") == "coffee" and slug("***") == "X"


def test_run_folders_are_sanitized_but_keep_their_prefix(tmp_path):
    run = FileEngineStorage(tmp_path).new_run(pd.Timestamp("2026-11-11"), "production_011-DAIRY PRODUCT")
    assert run.endswith("2026-11-11_production_011-DAIRY-PRODUCT")
    assert FileEngineStorage(tmp_path).new_run(pd.Timestamp("2026-11-11"), "eval_stage1").endswith("_eval_stage1")
