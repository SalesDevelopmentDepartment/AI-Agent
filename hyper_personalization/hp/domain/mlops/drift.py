from __future__ import annotations

import math

import numpy as np
import pandas as pd

EPS = 1e-4


def profile(values: pd.Series, n_bins: int = 10) -> dict:
    v = pd.to_numeric(values, errors="coerce").dropna().to_numpy(dtype=float)
    if not len(v):
        return {"edges": [], "props": [], "n": 0, "mean": None, "median": None}
    edges = np.unique(np.quantile(v, np.linspace(0, 1, n_bins + 1)[1:-1]))
    return {"edges": edges.tolist(), "props": _props(v, edges).tolist(), "n": int(len(v)),
            "mean": float(v.mean()), "median": float(np.median(v))}


def _props(v: np.ndarray, edges: np.ndarray) -> np.ndarray:
    counts = np.bincount(np.searchsorted(edges, v, side="right"), minlength=len(edges) + 1)
    return counts / max(counts.sum(), 1)


def psi(reference: dict, values: pd.Series) -> float | None:
    v = pd.to_numeric(values, errors="coerce").dropna().to_numpy(dtype=float)
    if not reference.get("n") or not len(v):
        return None
    ref = np.clip(np.asarray(reference["props"], dtype=float), EPS, None)
    cur = np.clip(_props(v, np.asarray(reference["edges"], dtype=float)), EPS, None)
    return float(np.sum((cur - ref) * np.log(cur / ref)))


def level(value: float | None, warning: float, alert: float) -> str:
    if value is None or math.isnan(value):
        return "tidak terukur"
    if value >= alert:
        return "alert"
    if value >= warning:
        return "waspada"
    return "stabil"
