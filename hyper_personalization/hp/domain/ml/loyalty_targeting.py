from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.preference import ppi
from hp.domain.ml import drift_risk, return_propensity, sku_propensity, uplift_model
from hp.domain.targeting.loyalty_sku import NEEDS_DISCOUNT, STABLE

UPLIFT_NONE = "no_predicted_uplift"


def apply(lines: pd.DataFrame, as_of, fav: pd.DataFrame, catf: pd.DataFrame, ml: dict, secret: bytes,
          full_gain: float, pp: pd.DataFrame | None = None) -> tuple[pd.Series, pd.DataFrame]:
    r = ml["rules"]
    reason = pd.Series("", index=fav["account_id"].astype(str).to_numpy(), dtype=object)
    cand = fav[fav["n_sku_days"] >= int(r["min_sku_days"])]
    if cand.empty:
        return reason, catf
    xb = ppi.join(sku_propensity.features(lines, cand, as_of, r["lookback_days"]), pp)
    p = pd.Series(sku_propensity.predict(ml["buy_model"], xb), index=xb.index)
    sure = p[p > float(r["p_sure"])].index
    reason[reason.index.difference(sure)] = NEEDS_DISCOUNT
    fr = return_propensity.frame(lines, as_of, r["shrink_k"]).reindex(pd.Index(sure)).dropna(subset=["interval_shrunk"])
    fr = ppi.join(fr, pp)
    risk = pd.Series(drift_risk.predict(ml["risk_model"], fr), index=fr.index) if len(fr) else pd.Series(dtype=float)
    cut = float(r["risk_ratio"]) * float(ml["risk_base_rate"])
    reason[risk[risk < cut].index] = STABLE
    reason[pd.Index(sure).difference(risk.index)] = STABLE
    ids = catf["account_id"].astype(str)
    score = ids.map(risk).fillna(0.0)
    if ml.get("uplift") is not None and len(fr):
        u = pd.Series(uplift_model.predict(ml["uplift"], fr), index=fr.index)
        explore = hmac_uniform(u.index.to_numpy(), secret, "loy|uplift|explore") < float(r["uplift_explore_share"])
        none = u.index[(u.to_numpy() <= 0) & ~explore]
        reason[none[reason.reindex(none).to_numpy() == ""]] = UPLIFT_NONE
        score = ids.map(u.rank(pct=True)).fillna(0.0)
        catf = catf.assign(uplift=ids.map(u).to_numpy())
    return reason, catf.assign(p_buy=ids.map(p).to_numpy(), drift_risk=ids.map(risk).to_numpy(),
                               affinity=np.asarray(score, dtype=float), overdue_ratio=float(full_gain))
