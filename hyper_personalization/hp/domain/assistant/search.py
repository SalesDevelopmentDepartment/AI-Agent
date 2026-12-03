from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

TEXT_COLUMNS = ("name", "brand", "category", "division")


def product_text(products: pd.DataFrame) -> pd.Series:
    def clean(v) -> str:
        s = "" if pd.isna(v) else str(v)
        return s.replace("_", " ").split("-", 1)[-1].strip() if s[:3].isdigit() else s.replace("_", " ").strip()

    parts = [products[c].map(clean) for c in TEXT_COLUMNS if c in products]
    text = parts[0].str.cat(parts[1:], sep=" | ") if len(parts) > 1 else parts[0]
    return text.str.strip(" |")


def catalog_key(texts: pd.Series, model: str) -> str:
    h = hashlib.sha256(model.encode())
    for t in texts:
        h.update(t.encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:16]


def normalise(m: np.ndarray) -> np.ndarray:
    return m / np.linalg.norm(m, axis=1, keepdims=True).clip(min=1e-9)


def top_k(query_vec: np.ndarray, matrix: np.ndarray, k: int,
          boost: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    q = query_vec / max(float(np.linalg.norm(query_vec)), 1e-9)
    score = matrix @ q
    if boost is not None:
        score = score + boost
    return np.argsort(-score)[:k], score
