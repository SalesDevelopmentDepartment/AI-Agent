from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.bundle.policy import ALREADY_TOGETHER, NO_ANCHOR
from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.preference import ppi
from hp.domain.ml import bundle_propensity, uplift_model

TOGETHER_ANYWAY = "buys_together_without_offer"
TOGETHER_UNLIKELY = "unlikely_to_buy_together"
UPLIFT_NONE = "no_predicted_uplift"
RULE_ONLY = (NO_ANCHOR, ALREADY_TOGETHER)


def pair_key(anchor: str, comp: str) -> str:
    return f"{anchor}|{comp}"


def apply(lines: pd.DataFrame, as_of, anchor: str, comp: str, elig: pd.DataFrame, catf: pd.DataFrame, ml: dict,
          model, secret: bytes, full_gain: float, pp: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    r = ml["rules"]
    fr = bundle_propensity.frame(lines, as_of, anchor, comp, float(r["shrink_k"]), int(r["lookback_days"]))
    fr = ppi.join(fr[bundle_propensity.candidates(fr, r)], pp)
    p = pd.Series(bundle_propensity.predict(model, fr), index=fr.index) if len(fr) else pd.Series(dtype=float)
    ids = elig["account_id"].astype(str)
    pe = ids.map(p)
    reopen = elig["ineligible_reason"].isin(RULE_ONLY).to_numpy() & pe.notna().to_numpy()
    elig = elig.copy()
    elig.loc[reopen, ["eligible", "ineligible_reason"]] = [True, ""]
    live = elig["eligible"].to_numpy(bool)
    for reason, bad in ((NO_ANCHOR, pe.isna().to_numpy()),
                        (TOGETHER_ANYWAY, (pe > float(r["p_max"])).to_numpy()),
                        (TOGETHER_UNLIKELY, (pe < float(r["p_min"])).to_numpy())):
        hit = live & bad
        elig.loc[hit, ["eligible", "ineligible_reason"]] = [False, reason]
        live = live & ~bad
    cid = catf["account_id"].astype(str)
    side = fr[["a_affinity", "c_affinity"]].prod(axis=1).pow(0.5)
    score = cid.map(side * (1.0 - p)).fillna(0.0)
    if ml.get("uplift") is not None and len(fr):
        u = pd.Series(uplift_model.predict(ml["uplift"], fr), index=fr.index)
        explore = hmac_uniform(u.index.to_numpy(), secret, "bnd|uplift|explore") < float(r["uplift_explore_share"])
        none = set(u.index[(u.to_numpy() <= 0) & ~explore])
        hit = elig["eligible"].to_numpy(bool) & ids.isin(none).to_numpy()
        elig.loc[hit, ["eligible", "ineligible_reason"]] = [False, UPLIFT_NONE]
        score = cid.map(u.rank(pct=True)).fillna(0.0)
        catf = catf.assign(uplift=cid.map(u).to_numpy())
    return elig, catf.assign(p_together=cid.map(p).to_numpy(), affinity=np.asarray(score, dtype=float),
                             overdue_ratio=float(full_gain))
