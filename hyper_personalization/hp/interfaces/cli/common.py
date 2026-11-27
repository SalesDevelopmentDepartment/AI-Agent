from __future__ import annotations

import json
from pathlib import Path

from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.csv_dataset import load_dataset


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"  -> {path}")


def to_json(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, "item") else str(o))


def load_prepared(data_dir):
    ds = load_dataset(data_dir)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info
