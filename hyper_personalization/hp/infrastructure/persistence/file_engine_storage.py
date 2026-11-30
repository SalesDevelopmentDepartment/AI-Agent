from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping

import numpy as np
import pandas as pd

from hp.application.ports import Artifact
from hp.domain.shared.identifiers import slug

STATE_FILE = "engine_state.json"


def _safe(tag: str) -> str:
    return "_".join(slug(part) for part in str(tag).split("_"))


def to_jsonable(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, pd.Timestamp):
        return str(o.date())
    return str(o)


class FileEngineStorage:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def load_state(self) -> dict | None:
        p = self.root / STATE_FILE
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def save_state(self, state: dict) -> None:
        (self.root / STATE_FILE).write_text(json.dumps(state, indent=2, default=to_jsonable, ensure_ascii=False),
                                            encoding="utf-8")

    def new_run(self, as_of: pd.Timestamp, tag: str) -> str:
        d = self.root / f"{pd.Timestamp(as_of):%Y-%m-%d}_{_safe(tag)}"
        d.mkdir(parents=True, exist_ok=True)
        return str(d)

    def write(self, run_id: str, files: Mapping[str, Artifact]) -> None:
        d = Path(run_id)
        for name, obj in files.items():
            p = d / name
            if isinstance(obj, pd.DataFrame):
                obj.to_csv(p, index=False)
            elif isinstance(obj, (dict, list)):
                p.write_text(json.dumps(obj, indent=2, default=to_jsonable, ensure_ascii=False), encoding="utf-8")
            else:
                p.write_text(str(obj), encoding="utf-8")

    def read_frame(self, run_id: str, name: str, dtype: dict | None = None) -> pd.DataFrame:
        return pd.read_csv(Path(run_id) / name, dtype=dtype)
