from __future__ import annotations

from hp.application.dataset_service import build_targeting
from hp.domain.readiness.gates import compute_metrics, evaluate_gates


def run_readiness(ds: dict, lines, prep_info: dict, cfg: dict, as_of, secret: bytes) -> tuple[dict, list[dict]]:
    scored, _ = build_targeting(ds, lines, cfg, as_of, secret)
    metrics = compute_metrics(ds["lines"], lines, prep_info, ds["accounts"], as_of, cfg["offer"]["category"], scored)
    return metrics, evaluate_gates(metrics, cfg["phase0_thresholds"])
