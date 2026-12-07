from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.preference import ppi
from hp.domain.ml import supplier_propensity, uplift_model

BUYS_ANYWAY = "will_buy_promo_sku_without_offer"
UNLIKELY = "unlikely_to_buy_promo_sku"
UPLIFT_NONE = "no_predicted_uplift"


def apply(lines: pd.DataFrame, as_of, frame: pd.DataFrame, t: pd.DataFrame, catf: pd.DataFrame, reason: pd.Series,
          ml: dict, model, secret: bytes, full_gain: float,
          pp: pd.DataFrame | None = None) -> tuple[pd.Series, pd.DataFrame]:
    r = ml["rules"]
    live = frame[frame["reason"] == ""]
    if live.empty:
        return reason, catf
    x = ppi.join(supplier_propensity.features(lines, live, t, as_of), pp)
    p = pd.Series(supplier_propensity.predict(model, x), index=x.index)
    reason = reason.copy()
    reason[p[p > float(r["p_max"])].index] = BUYS_ANYWAY
    reason[p[p < float(r["p_min"])].index] = UNLIKELY
    ids = catf["account_id"].astype(str)
    score = ids.map(1.0 - p).fillna(0.0) * catf["affinity"].fillna(0.0).to_numpy()
    if ml.get("uplift") is not None:
        u = pd.Series(uplift_model.predict(ml["uplift"], x), index=x.index)
        explore = hmac_uniform(u.index.to_numpy(), secret, "sup|uplift|explore") < float(r["uplift_explore_share"])
        none = u.index[(u.to_numpy() <= 0) & ~explore]
        reason[none[reason.reindex(none).to_numpy() == ""]] = UPLIFT_NONE
        score = ids.map(u.rank(pct=True)).fillna(0.0)
        catf = catf.assign(uplift=ids.map(u).to_numpy())
    return reason, catf.assign(p_buy=ids.map(p).to_numpy(), affinity=np.asarray(score, dtype=float),
                               overdue_ratio=float(full_gain))
