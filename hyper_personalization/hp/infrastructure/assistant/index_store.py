from __future__ import annotations

from pathlib import Path

import numpy as np


class IndexStore:
    def __init__(self, root: str | Path = "outputs/assistant"):
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        return self.root / f"product_index_{key}.npz"

    def load(self, key: str) -> tuple[np.ndarray, np.ndarray] | None:
        p = self._path(key)
        if not p.exists():
            return None
        d = np.load(p, allow_pickle=False)
        return d["skus"], d["vectors"]

    def save(self, key: str, skus: np.ndarray, vectors: np.ndarray) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        for old in self.root.glob("product_index_*.npz"):
            old.unlink()
        np.savez_compressed(self._path(key), skus=skus.astype(str), vectors=vectors.astype(np.float32))
