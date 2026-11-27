from __future__ import annotations

import numpy as np

from hp.domain.experiment.randomization import hmac_uniform

GLOBAL_HOLDOUT_SALT = "PEPITO|global_holdout"


def global_holdout_mask(account_ids, secret: bytes, share: float | None) -> np.ndarray:
    ids = np.asarray([str(v) for v in account_ids])
    if not share:
        return np.zeros(len(ids), dtype=bool)
    return hmac_uniform(ids, secret, GLOBAL_HOLDOUT_SALT) < float(share)
