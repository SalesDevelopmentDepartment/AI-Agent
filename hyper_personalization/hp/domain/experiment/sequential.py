from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np


_N = NormalDist()


def _phi_cdf(x: np.ndarray) -> np.ndarray:
    return 0.5 * (1.0 + np.vectorize(math.erf)(x / math.sqrt(2.0)))


def obf_boundaries(alpha: float = 0.05, n_stages: int = 1) -> list[float]:
    if n_stages == 1:
        return [_N.inv_cdf(1 - alpha / 2)]
    if n_stages != 2:
        raise ValueError("Hanya 1 atau 2 tahap yang didukung.")
    rho = math.sqrt(0.5)
    sd = math.sqrt(1 - rho ** 2)

    def no_cross(c: float) -> float:
        b1 = c * math.sqrt(2.0)
        z1 = np.linspace(-b1, b1, 4001)
        dens = np.exp(-z1 ** 2 / 2) / math.sqrt(2 * math.pi)
        inner = _phi_cdf((c - rho * z1) / sd) - _phi_cdf((-c - rho * z1) / sd)
        return float(np.trapezoid(dens * inner, z1))

    lo, hi = 1.0, 4.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if no_cross(mid) < 1 - alpha:
            lo = mid
        else:
            hi = mid
    c = (lo + hi) / 2
    return [c * math.sqrt(2.0), c]
